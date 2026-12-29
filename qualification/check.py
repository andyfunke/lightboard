"""Verify the delivered bytes, then execute all original feature and ROOT tests."""
from pathlib import Path
import hashlib
import json
import sys
import unittest

root = Path(__file__).resolve().parent
package = root.parent / "lightboard"
report = json.loads((root / "delivery.json").read_bytes())
for rel, expected in report["files"].items():
    name = Path(rel).name
    path = package / name if name.endswith(".py") else root.parent / name if name == "USAGE.md" else root / rel
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit("changed " + rel)

sys.path.insert(0, str(package))
suite = unittest.TestSuite()
for group in ("Ledger", "Graph", "Host", "ROOT"):
    suite.addTests(unittest.TestLoader().discover(str(root / "tests" / group)))
out = unittest.TextTestRunner().run(suite)
if out.testsRun != 28 or out.skipped or not out.wasSuccessful():
    raise SystemExit(1)
