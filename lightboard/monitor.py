"""Private host observations. A report from a sensor never grants permission."""
import json
import secrets


class Monitor:
    def __init__(self, ledger, revision):
        self.db = ledger
        self.revision = revision
        with ledger._write():
            ledger._db.execute("""CREATE TABLE IF NOT EXISTS signals (
                seq INTEGER PRIMARY KEY, scope TEXT, call TEXT, occurrence TEXT,
                source TEXT, stage TEXT, binding TEXT, witness TEXT)""")
            ledger._db.execute("CREATE INDEX IF NOT EXISTS signals_call ON signals(call,seq)")

    def hook(self, event, data, *, gate=None):
        session = data["session_id"]
        if event not in ("PreToolUse", "PostToolUse"):
            self.observe("lifecycle", session, data.get("tool_use_id") or secrets.token_hex(), event, data)
            return True
        tool = data["tool_name"]
        if not isinstance(tool, str) or not tool:
            raise ValueError("missing tool")
        call = data["tool_use_id"]
        operand = [self.revision, data.get("turn_id"), data.get("agent_id"), data.get("cwd"),
                   tool, data["tool_input"]]
        binding = self.db._ref("binding", operand)
        pre = event == "PreToolUse"
        # A trusted policy can withhold. It cannot bypass the host permission system.
        allowed = not pre or gate is None or gate(operand) is True
        return self._record("hook", session, call, "pre" if pre else "post",
                            data, binding, allowed, tool)

    def ingest(self, message):
        """Read one App Server notification or an OTLP JSON log export."""
        if "method" in message:
            p = message["params"]
            item = p.get("item") or {}
            call = item.get("id") or p.get("turnId") or p.get("turn",{}).get("id")
            thread = p.get("threadId") or p.get("thread",{}).get("id")
            return self.observe("app" if item else "lifecycle", thread,
                                call or secrets.token_hex(), message["method"], message)
        count = 0
        for resource in message["resourceLogs"]:
            for scope in resource["scopeLogs"]:
                for record in scope["logRecords"]:
                    attrs = {a["key"]:a["value"].get("stringValue") for a in record.get("attributes",[])}
                    event = record.get("eventName") or attrs.get("event.name")
                    if event in ("codex.tool_decision","codex.tool_result"):
                        self.observe("otel", attrs.get("conversation.id") or attrs.get("thread_id") or "unattributed",
                                     attrs.get("call_id") or secrets.token_hex(), event, record)
                        count += 1
        return count

    def observe(self, source, session, call, stage, data):
        if source not in {"app","otel","effect","decision","lifecycle"}:
            raise ValueError("unknown observer")
        return self._record(source, session, call, stage, data)

    def _record(self, source, session, call, stage, data, binding=None, allowed=True, tool=None):
        if not all(isinstance(x,str) and x for x in (session,call,stage)):
            raise ValueError("missing observation identity")
        db = self.db
        scope = db._ref("scope", session)
        ident = db._ref("call", [session,call])
        witness = db._ref("witness", data)
        with db._write():
            sql = db._db.execute
            first = sql("SELECT occurrence FROM signals WHERE call=? ORDER BY seq LIMIT 1",
                        (ident,)).fetchone()
            key = first[0] if first else secrets.token_hex(16)
            if source == "hook":
                last = sql("SELECT stage,binding FROM signals WHERE call=? AND source='hook' "
                           "AND stage!='anomaly' ORDER BY seq DESC LIMIT 1",(ident,)).fetchone()
                if (stage == "pre" and last) or (stage == "post" and last != ("pre",binding)):
                    stage = "anomaly"
                elif not allowed:
                    stage = "held"
            fields = dict(evidence=witness, phase=db._ref("phase",stage),
                          actor=db._ref("actor",source))
            if tool:
                fields.update(operation=db._ref("operation",tool), binding=binding)
            if not first:
                parent = None
                parent_id = data.get("parent_tool_use_id") if isinstance(data,dict) else None
                if parent_id:
                    row = sql("SELECT occurrence FROM signals WHERE call=? LIMIT 1",
                              (db._ref("call",[session,parent_id]),)).fetchone()
                    if row:
                        parent = row[0]
                    else:
                        fields["reason"] = db._ref("reason","missing parent")
                fields.update(parent=parent, revision=db._ref("revision",self.revision),
                              ticket=ident, purpose=scope, payload_ref=witness)
                fields.setdefault("operation",db._ref("operation",stage))
            # Sensor-only histories must never qualify as executed or consumed.
            db._append(key, "sensor_"+(stage if source=="hook" else source), fields)
            sql("INSERT INTO signals VALUES(NULL,?,?,?,?,?,?,?)",
                (scope,ident,key,source,stage if source=="hook" else db._ref("stage",stage),
                 binding,witness))
            return stage not in ("anomaly","held")

    def audit(self):
        with self.db._lock:
            rows = self.db._db.execute("""SELECT call,
                max(source='hook' AND stage='pre'), max(source='hook' AND stage='post'),
                max(source IN ('app','otel','effect')), sum(stage='anomaly'),
                max(stage='held') FROM signals GROUP BY call""").fetchall()
        return dict(paired=sum(post for _,_,post,*_ in rows),
                    pending=[k for k,pre,post,*_ in rows if pre and not post],
                    unmatched=sum(obs and not pre for _,pre,_,obs,*_ in rows),
                    unmatched_ids=[k for k,pre,_,obs,*_ in rows if obs and not pre],
                    anomalies=sum(a for *_,a,h in rows), held=sum(h for *_,h in rows),
                    independent=sum(obs for _,_,_,obs,*_ in rows), external="unknown")


def divergence(expected, received):
    """First broken commitment. Callers select fields from a trusted specification."""
    if not isinstance(received, dict):
        return "envelope"
    for field, value in expected.items():
        if field not in received or json.dumps(received[field],sort_keys=True) != json.dumps(value,sort_keys=True):
            return field
    return None


def rescue(ledger, key, expected, observed, evidence, reader):
    """Trusted host supplies an independently recovered result, never a command to rerun."""
    row = next(r for r in ledger.events() if r["id"] == key)
    if (not evidence or not expected.get("ticket") or divergence(expected, observed)
            or row["payload_ref"] != ledger._ref("payload",expected)):
        raise ValueError("unbound recovery")
    ledger.reconcile(key, "returned", evidence, result=observed)
    return ledger.consume(key,observed,"reader",reader)
