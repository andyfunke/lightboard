"""Pure Lightboard projections. Ledger occurrence IDs survive every view."""
import csv
import hashlib
import io
import json
import re
from collections import Counter
from copy import deepcopy


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(obj):
    return hashlib.sha256(_json(obj).encode()).hexdigest()


def project(events):
    nodes = deepcopy(list(events))
    edges, seen = [], set()
    for row in nodes:
        key, parent = row["id"], row["parent"]
        if not isinstance(key, str) or not key or key in seen or not row["history"] or row["history"][-1] != row["state"]:
            raise ValueError("invalid occurrence or history")
        if parent is not None:
            if parent not in seen:
                raise ValueError("unknown or later parent")
            edges.append(dict(source=parent, target=key, kind="dependency"))
        seen.add(key)
    return dict(schema="lightboard/1", nodes=nodes, edges=edges)


def _plane(rows, field):
    dictionary, positions, known = {}, [], []
    for row in rows:
        present = field in row
        known.append("1" if present else "0")
        value = _json(row.get(field))
        positions.append(dictionary.setdefault(value, len(dictionary)) if present else 0)
    width = max(1, (len(dictionary) - 1).bit_length())
    return dict(values=[json.loads(v) for v in dictionary], known="".join(known),
                width=width, bits="".join(format(n, f"0{width}b") for n in positions))


def encode(graph):
    if _json(project(graph["nodes"])) != _json(graph):
        raise ValueError("inconsistent graph")
    planes = {}
    for name in ("nodes", "edges"):
        rows = graph[name]
        fields = sorted({key for row in rows for key in row})
        planes[name] = dict(count=len(rows), columns={k: _plane(rows, k) for k in fields})
    return dict(schema="lightboard/loom-1", planes=planes, digest=_digest(graph))


def _restore(table):
    n = table["count"]
    columns = table["columns"]
    if type(n) is not int or n < 0 or bool(n) != bool(columns):
        raise ValueError("invalid population")
    for plane in columns.values():
        width, bits, known = plane["width"], plane["bits"], plane["known"]
        if (width != max(1, (len(plane["values"])-1).bit_length()) or len(known) != n
                or len(bits) != n * width or set(bits + known) - {"0", "1"}):
            raise ValueError("invalid plane")
    rows = [{} for _ in range(n)]
    for field, plane in columns.items():
        width = plane["width"]
        for i, flag in enumerate(plane["known"]):
            if flag == "1":
                index = int(plane["bits"][i*width:(i+1)*width], 2)
                rows[i][field] = deepcopy(plane["values"][index])
    return rows


def decode(packet):
    try:
        graph = {k: _restore(packet["planes"][k]) for k in ("nodes", "edges")}
        graph["schema"] = "lightboard/1"
        if _json(encode(graph)) != _json(packet):
            raise ValueError("corrupted or noncanonical packet")
        return graph
    except (TypeError, KeyError, IndexError, AttributeError) as exc:
        raise ValueError("malformed Loom packet") from exc


def trace(graph, key):
    rows = {r["id"]: r for r in graph["nodes"]}
    path, seen = [], set()
    while key is not None:
        if key in seen or key not in rows:
            raise ValueError("broken ancestry")
        seen.add(key)
        path.append(key)
        key = rows[key]["parent"]
    return path


_AXES = dict(activity="operation", authority="binding", chronology="history",
             dependency="parent", consumption="reader", intervention="reason",
             patron="actor", artifact="result", harmonic="effect", rail="ticket", product="revision")


def view(graph, axis):
    field = _AXES[axis.lower()]
    return [dict(id=r["id"], index=i, known=field in r, value=deepcopy(r.get(field)))
            for i, r in enumerate(graph["nodes"])]


def qualify(graph):
    rows = graph["nodes"]
    required = ["proposed", "authorized", "attempted", "returned", "consuming", "consumed"]
    used = [r for r in rows if r["history"] == required and r["state"] == "consumed"
            and all(r.get(k) for k in ("binding", "reader", "result", "effect"))]
    attained = bool(rows) and len(used) == len(rows)
    scores = dict.fromkeys("continuity consumption economy independence recall correspondence resonance conservation acquisition".split())
    if attained:
        scores.update(continuity=1, consumption=1, correspondence=1,
                      conservation=int(decode(encode(graph)) == graph))
    return dict(attained=attained, scope="local reader completion", counts=len(rows),
                witnessed=len(used), scores=scores, independent="unknown")


def match_scope(ledger, graph, premise, payloads, key):
    """Rebind private observations to one explicitly shared comparison key.

    Supply the original per-ID payloads locally. Never export them or the key.
    The ledger checks each payload under its own salt before any join.
    """
    import hmac
    if not isinstance(key, bytes) or len(key) < 32 or not premise:
        raise ValueError("explicit premise and shared private comparison key required")
    if _json(project(ledger.events())) != _json(graph):
        raise ValueError("wrong ledger")
    def tag(value):
        return hmac.digest(key, _json(value).encode(), "sha256").hex()
    work = []
    for r in graph["nodes"]:
        if r["id"] not in payloads or ledger._ref("payload", payloads[r["id"]]) != r["payload_ref"]:
            raise ValueError("unverified input")
        if r["operation"].startswith("ref_"):
            raise ValueError("unmatched private operation")
        work.append(tag([premise, r["revision"], r["operation"], payloads[r["id"]]]))
    return dict(graph=_digest(graph), premise=tag(premise), work=work)


def compare(left, right, *, scopes=None):
    a, b = left["nodes"], right["nodes"]
    if not a or not b or {r["revision"] for r in a} != {r["revision"] for r in b}:
        raise ValueError("unmatched revisions")
    for g in (left, right):
        if _json(project(g["nodes"])) != _json(g):
            raise ValueError("broken correspondence")
    if scopes is None:
        return dict(delta=len(b)-len(a), recurrent=None, added=None, removed=None,
                    causal=False, transfer="unknown", reason="shared input scope required")
    first, second = scopes
    if not first.get("premise") or first["premise"] != second["premise"]:
        raise ValueError("different comparison premises")
    for g, scope in ((left,first),(right,second)):
        if scope["graph"] != _digest(g) or len(scope["work"]) != len(g["nodes"]):
            raise ValueError("stale comparison")
    before, after = Counter(first["work"]), Counter(second["work"])
    recurrent = sum((before & after).values())
    return dict(delta=len(b)-len(a), recurrent=recurrent, added=sum((after-before).values()),
                removed=sum((before-after).values()), causal=False, transfer="unknown",
                witnessed_delta=qualify(right)["witnessed"]-qualify(left)["witnessed"])


def _cell(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}", value):
        raise ValueError("unsafe projection label")
    return value


def atlas(graph):
    if _json(project(graph["nodes"])) != _json(graph):
        raise ValueError("broken graph correspondence")
    nodes = graph["nodes"]
    if not 0 < len(nodes) <= 100000:
        raise ValueError("Atlas requires 1 to 100000 occurrences")
    folder = "lightboard-projection"
    legend = dict(schema="atlas-handshake-legend/v1", origin=folder, applications=[],
                  routes=[], matrix=[], ports=[], stats=dict(exchanges=len(nodes)),
                  runs=[dict(folder=folder, exchanges=len(nodes), records=len(nodes))])
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow("folder exchange parent ticket revision giver taker phase operator outcome witness checks PASS HOLD FAIL ran consumed actor reader_ref".split())
    for i, row in enumerate(nodes, 1):
        state = _cell(row["state"])
        status = "FAIL" if state in {"failed", "reader_failed"} else "HOLD"
        key = _cell(row["id"])
        writer.writerow([folder, key, _cell(row["parent"]) if row["parent"] else "",
                         _cell(row.get("ticket", key)), _cell(row["revision"]),
                         "lightboard.host", "lightboard.ledger",
                         _cell(row.get("phase", state)), _cell(row["operation"]), state,
                         f"projection/{folder}/occurrences#L{i}-L{i}",
                         _json([["projection", status]]), 0, int(status=="HOLD"), int(status=="FAIL"),
                         "attempted" in row["history"], state == "consumed",
                         _cell(row["actor"]) if row.get("actor") else "",
                         _cell(row["reader"]) if row.get("reader") else ""])
    text = stream.getvalue()
    if len(text.encode()) > 24 * 1024 * 1024:
        raise ValueError("split large projections before exporting")
    return {"legend.json": _json(legend), "exchanges.csv": text}
