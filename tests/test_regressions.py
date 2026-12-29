"""Preserve the independent examination's three counterexamples."""
import secrets
import unittest

from lightboard import Ledger, project, compare, atlas, Host
from lightboard.graph import match_scope
from test_boundary import chiron


class Regressions(unittest.TestCase):
    def make_run(self, payload):
        journal = Ledger(":memory:")
        self.addCleanup(journal.close)
        host = Host(journal, chiron, "r1", {"digest": True})
        out = host.run("digest", payload)
        journal.consume(out["id"], out["result"], "reader", len)
        return host, out["id"]

    def test_shared_observation(self):
        key = secrets.token_bytes(32)
        samples = []
        for payload in ("abc", "abc", "different"):
            host, oid = self.make_run(payload)
            graph = project(host.replay())
            scope = match_scope(host.ledger, graph, "trial", {oid: payload}, key)
            samples.append((graph, scope))
            with self.assertRaises(ValueError):
                match_scope(host.ledger, graph, "trial", {oid: "wrong"}, key)
        a, b, c = samples
        self.assertIsNone(compare(a[0], b[0])["recurrent"])
        self.assertEqual(compare(a[0], b[0], scopes=(a[1],b[1]))["recurrent"], 1)
        self.assertEqual(compare(a[0], c[0], scopes=(a[1],c[1]))["recurrent"], 0)

    def test_edited_dependency(self):
        h, oid = self.make_run("abc")
        h.run("length", "abc", parent=oid)
        graph = project(h.replay())
        self.assertEqual(len(graph["edges"]), 1)
        graph["edges"] = []
        for export in (atlas,h.export):
            with self.assertRaises(ValueError):
                export(graph)
