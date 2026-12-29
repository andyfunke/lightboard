"""Independent pressure checks on the public API. No model, network or secret needed."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from lightboard.ledger import Ledger
from lightboard.graph import project, encode, decode, atlas


class Pressure(unittest.TestCase):
    def test_two_process_connections(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observations.sqlite3"
            a, b = Ledger(path), Ledger(path)
            try:
                key = a.begin("read", "r", payload="private-canary-42917")
                a.mark(key, "authorized")
                a.mark(key, "attempted")
                a.mark(key, "returned", result="abc")
                def read(board):
                    try:
                        return board.consume(key, "abc", "reader", len)
                    except ValueError:
                        return "blocked"
                with ThreadPoolExecutor(2) as pool:
                    self.assertCountEqual(pool.map(read, [a,b]), [3,"blocked"])
                self.assertEqual(b.events()[0]["state"], "consumed")
                graph = project(b.events())
                self.assertEqual(decode(encode(graph)), graph)
                self.assertNotIn("private-canary-42917", json.dumps(atlas(graph)))
            finally:
                a.close()
                b.close()
            self.assertNotIn(b"private-canary-42917", path.read_bytes())

    def test_resume_never_calls_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "interrupted.sqlite3"
            b = Ledger(path)
            key = b.begin("write", "r")
            b.mark(key, "authorized")
            b.mark(key, "attempted")
            b.close()
            b = Ledger(path)
            try:
                self.assertEqual(b.pending(), [key])
                with self.assertRaises(ValueError):
                    b.reconcile(key,"returned",None,result="ok")
                b.reconcile(key,"returned","file verified",result="ok")
                self.assertEqual(b.pending(), [])
                self.assertEqual(b.events()[0]["history"].count("attempted"), 1)
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
