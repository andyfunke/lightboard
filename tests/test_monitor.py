import json
import tempfile
import unittest
from pathlib import Path
from lightboard.ledger import Ledger
from lightboard.monitor import Monitor, rescue, divergence


class TestMonitor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"board.sqlite"
        self.db = Ledger(self.path)
        self.addCleanup(self.db.close)
        self.m = Monitor(self.db, "r1")
        self.call = dict(session_id="owner", tool_use_id="id", tool_name="future",
                         cwd="/x", tool_input={"secret":"never-store-me"})

    def test_restart_and_join(self):
        self.m.hook("PreToolUse", self.call)
        other = Ledger(self.path)
        try:
            monitor = Monitor(other, "r1")
            monitor.hook("PostToolUse", dict(self.call, tool_response="answer"))
            monitor.observe("app", "owner", "id", "item/completed", self.call)
            monitor.observe("otel", "owner", "id", "codex.tool_result", self.call)
            self.assertEqual(monitor.audit()["paired"], 1)
            self.assertEqual(monitor.audit()["unmatched"], 0)
            self.assertNotIn("never-store-me", str(list(other._db.iterdump())))
            self.assertNotIn("consumed", str(other.events()))
        finally:
            other.close()

    def test_counterexamples(self):
        self.m.hook("PreToolUse", self.call)
        for phase, data in [("PreToolUse", self.call), ("PostToolUse", dict(self.call,cwd="/new")),
                            ("PostToolUse", dict(self.call,tool_use_id="orphan"))]:
            self.assertFalse(self.m.hook(phase, data))
        self.m.observe("app","owner","web","item/started",{})
        self.assertEqual(self.m.audit()["unmatched"],1)
        self.assertEqual(self.m.audit()["anomalies"],3)

    def test_native_streams(self):
        self.m.hook("PreToolUse", self.call)
        self.m.ingest(dict(method="item/started",params=dict(threadId="owner",item=dict(id="id"))))
        attrs = [dict(key=k,value=dict(stringValue=v)) for k,v in
                 [("conversation.id","owner"),("call_id","id"),("event.name","codex.tool_result")]]
        otlp = dict(resourceLogs=[dict(scopeLogs=[dict(logRecords=[dict(attributes=attrs)])])])
        self.assertEqual(self.m.ingest(otlp),1)
        self.assertEqual(self.m.audit()["unmatched"],0)
        self.assertEqual(len(self.m.audit()["pending"]),1)
        self.assertFalse(self.m.hook("PreToolUse",dict(self.call,tool_use_id="blocked"),
                                     gate=lambda _:False))
        from lightboard.graph import atlas,project
        self.assertIn("exchanges.csv",atlas(project(self.db.events())))

    def test_transmission(self):
        req = dict(ticket="t", obligations=["a","b"], revision="r1")
        self.assertIsNone(divergence(req, dict(req)))
        for field in req:
            self.assertEqual(divergence(req, dict(req, **{field:"bad"})), field)
        key = self.db.begin("write","r1",payload=req)
        self.db.mark(key,"authorized")
        self.db.mark(key,"attempted")
        reply = dict(req, value=1)
        with self.assertRaises(ValueError):
            rescue(self.db,key,req,reply,None,lambda x:x)
        self.assertIn(key,self.db.pending())
        self.assertEqual(rescue(self.db,key,req,reply,"receipt",lambda x:x["value"]),1)
        with self.assertRaises(ValueError):
            rescue(self.db,key,req,reply,"receipt",lambda x:x)
