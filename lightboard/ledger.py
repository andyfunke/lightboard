"""Local append-only evidence. The caller owns authorization and physical work."""
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager

_NEXT = {
    "proposed": {"authorized", "held", "denied", "withdrawn", "superseded", "failed"},
    "authorized": {"attempted", "withdrawn", "superseded", "held", "failed"},
    "attempted": {"returned", "failed", "unknown"},
    "returned": {"consuming", "superseded", "withdrawn", "unused"},
    "consuming": {"consumed", "reader_failed", "unknown"},
    "held": {"withdrawn", "superseded"},
}
_PUBLIC = frozenset("read write digest length compare shell reader host ada chiron client tool".split())


def _bytes(value):
    if isinstance(value, bytes):
        return b"bytes:" + value
    blob = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if json.loads(blob) != value:
        raise ValueError("lossy evidence representation")
    return b"json:" + blob.encode()


class Ledger:
    def __init__(self, path):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, timeout=15, check_same_thread=False)
        self._db.execute("PRAGMA synchronous=FULL")
        self._cost = self._faults = 0
        with self._write():
            self._db.execute("CREATE TABLE IF NOT EXISTS scope (id INTEGER PRIMARY KEY, salt BLOB NOT NULL)")
            self._db.execute("INSERT OR IGNORE INTO scope VALUES (1,?)", (secrets.token_bytes(32),))
            self._key = self._db.execute("SELECT salt FROM scope WHERE id=1").fetchone()[0]
            self._db.execute("CREATE TABLE IF NOT EXISTS journal (seq INTEGER PRIMARY KEY, "
                             "id TEXT NOT NULL, state TEXT NOT NULL, details TEXT NOT NULL)")
            self._db.execute("CREATE INDEX IF NOT EXISTS by_occurrence ON journal(id,seq)")

    @contextmanager
    def _write(self):
        with self._lock:
            start = time.monotonic_ns()
            try:
                with self._db:
                    self._db.execute("BEGIN IMMEDIATE")
                    yield
            except BaseException:
                self._faults += 1
                raise
            finally:
                self._cost += time.monotonic_ns() - start

    def _ref(self, field, value):
        return "ref_" + hmac.digest(self._key, field.encode() + b"\0" + _bytes(value), "sha256").hex()

    def _details(self, meta):
        out = {}
        for key, value in meta.items():
            if key in ("actor", "purpose", "reader") and isinstance(value, str) and value in _PUBLIC:
                out[key] = value
            elif key in ("binding", "ticket", "phase", "actor", "purpose", "reader", "attempt",
                         "reason", "result", "effect", "evidence", "trigger", "capability", "retry"):
                out[key] = self._ref(key, value)
            else:
                out[self._ref("field", key)] = self._ref("metadata", [key, self._ref("value", value)])
        return out

    def _append(self, key, state, details):
        self._db.execute("INSERT INTO journal(id,state,details) VALUES (?,?,?)",
                         (key, state, json.dumps(details)))

    def _last(self, key):
        row = self._db.execute("SELECT state,details FROM journal WHERE id=? ORDER BY seq DESC LIMIT 1",
                               (key,)).fetchone()
        if row is None:
            raise ValueError("unknown occurrence")
        return row[0], json.loads(row[1])

    def begin(self, operation, revision, parent=None, payload=None, **metadata):
        if not isinstance(operation, str) or not operation or not isinstance(revision, str) or not revision:
            raise ValueError("operation and revision required")
        key = secrets.token_hex(16)
        details = self._details(metadata)
        details["operation"] = operation if operation in _PUBLIC else self._ref("operation", operation)
        details["revision"] = revision if re.fullmatch(r"r[0-9]*|[0-9a-f]{40}|[0-9a-f]{64}", revision) else self._ref("revision", revision)
        details["payload_ref"] = self._ref("payload", payload)
        with self._write():
            if parent is not None:
                self._last(parent)
            details["parent"] = parent
            self._append(key, "proposed", details)
        return key

    def mark(self, key, state, **metadata):
        if state in {"consuming", "consumed", "reader_failed"}:
            raise ValueError("reader transitions require consume")
        if state == "returned" and "result" not in metadata:
            raise ValueError("return requires an observed result")
        with self._write():
            current, _ = self._last(key)
            if state not in _NEXT.get(current, set()) or current == "consuming":
                raise ValueError("invalid transition")
            self._append(key, state, self._details(metadata))

    def consume(self, key, result, reader, callback):
        if not reader or not callable(callback):
            raise ValueError("reader and callback required")
        with self._write():
            current, data = self._last(key)
            if current != "returned" or data["result"] != self._ref("result", result):
                raise ValueError("stale, different or already claimed return")
            self._append(key, "consuming", self._details({"reader": reader}))
        # The durable claim precedes the callback. Never retry an interrupted effect.
        try:
            effect = callback(result)
        except Exception as exc:
            with self._write():
                if self._last(key)[0] == "consuming":
                    self._append(key, "reader_failed", self._details({"reason": type(exc).__name__}))
            raise
        with self._write():
            if self._last(key)[0] != "consuming":
                raise ValueError("reader claim independently reconciled")
            self._append(key, "consumed", self._details({"effect": effect}))
        return effect

    def events(self):
        rows = {}
        with self._lock:
            for seq, key, state, raw in self._db.execute("SELECT seq,id,state,details FROM journal ORDER BY seq"):
                row = rows.setdefault(key, dict(id=key, history=[], records=[]))
                fields = json.loads(raw)
                row.update(fields)
                row["state"] = state
                row["history"].append(state)
                row["records"].append(dict(sequence=seq, state=state, fields=fields))
        return list(rows.values())

    def pending(self):
        return [r["id"] for r in self.events() if r["state"] in {"attempted", "consuming", "unknown"}]

    def reconcile(self, key, state, evidence, **observed):
        if not evidence:
            raise ValueError("independent effect evidence required")
        with self._write():
            current, _ = self._last(key)
            if current not in ("consuming", "attempted") or state not in _NEXT[current]:
                raise ValueError("not an interrupted effect")
            if (state == "consumed" and "effect" not in observed) or (state == "returned" and "result" not in observed):
                raise ValueError("missing observation")
            self._append(key, state, self._details(dict(observed, evidence=evidence)))

    def coverage(self):
        rows = self.events()
        counts = {}
        for row in rows:
            counts[row["state"]] = counts.get(row["state"], 0) + 1
        return dict(external="unknown", bootstrap="unknown", local="observed" if rows else "empty",
                    states=counts, write_ns=self._cost, faults=self._faults)

    def close(self):
        with self._lock:
            self._db.close()
