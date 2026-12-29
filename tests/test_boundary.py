"""Exercise installed Lightboard and a real Chiron checkout, including the scope regression."""
import json
import os
from pathlib import Path
import sys
import unittest

from lightboard.host import Host
from lightboard.ledger import Ledger
from lightboard.graph import project, decode, encode, view, trace, qualify

scripts = Path(os.environ["CONSTELLATION_ROOT"]).resolve() / "skills/chiron-constellation/scripts"
sys.path.insert(0, str(scripts))
import chiron


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger(":memory:")
        self.addCleanup(self.ledger.close)

    def test_label_and_claim_cannot_supply_authority(self):
        seen = []
        def handler(name):
            seen.append((name, self.ledger.events()[-1]["state"]))
            return len(name)
        h = Host(self.ledger, chiron, "r", {"compare":True, "build":True}, required="execute-browser")
        h.register("compare", handler, "compare-evidence")
        h.register("build", handler, "execute-browser")
        for label in ("write plan.json","prepare plan","generate feature cards"):
            self.assertEqual(h.run("compare", label, required="compare-evidence")["state"], "held")
        self.assertEqual(seen, [])
        result=h.run("build", "write plan.json")
        self.assertEqual(result["result"],15)
        self.assertEqual(seen,[("write plan.json","attempted")])
        # Minimal callback demonstrates binding only. No browser build is claimed.
        self.assertEqual(len(self.ledger.events()),4)

    def test_real_consumer(self):
        h = Host(self.ledger,chiron,"r",{"digest":True})
        r=h.run("digest","hello")
        self.assertFalse(qualify(project(h.replay()))["attained"])
        self.assertEqual(self.ledger.consume(r["id"],r["result"],"reader",len),64)
        graph=project(h.replay())
        self.assertTrue(qualify(graph)["attained"])
        self.assertEqual(trace(decode(encode(graph)),r["id"]),[r["id"]])
        self.assertEqual(view(graph,"consumption")[0]["value"],"reader")

    def test_mcp_denies_unregistered_effect(self):
        host=Host(self.ledger,chiron,"r",{"digest":True})
        payload={"jsonrpc":"2.0","method":"tools/call","id":3,
                 "params":{"name":"shell","arguments":{"payload":"whoami"}}}
        answer=host.rpc(payload)
        self.assertTrue("error" in answer or answer.get("result",{}).get("isError"))
        self.assertFalse(any("attempted" in e["history"] for e in host.replay()))


if __name__ == "__main__":
    unittest.main()
