import unittest

def rail():
    import os, pathlib, sys
    paths = [pathlib.Path(os.environ["CONSTELLATION_ROOT"])] if "CONSTELLATION_ROOT" in os.environ else []
    for base in paths + list(pathlib.Path(__file__).resolve().parents) + list(pathlib.Path.cwd().resolve().parents):
        p = base / "skills" / "chiron-constellation" / "scripts"
        if (p / "chiron.py").exists():
            sys.path.insert(0, str(p))
            import chiron
            return chiron
    raise RuntimeError("set CONSTELLATION_ROOT to the pinned checkout")

class Root(unittest.TestCase):
    def test_p01_ledger_graph_ids(self):
        from ledger import Ledger
        from graph import project
        board=Ledger(":memory:")
        ids=[board.begin("read","r") for _ in range(2)]
        self.assertEqual([r["id"] for r in project(board.events())["nodes"]],ids)
        self.assertEqual(len(set(ids)),2)

    def test_p02_ledger_host_held(self):
        from ledger import Ledger
        from host import Host
        board=Ledger(":memory:")
        key=board.begin("write","r")
        board.mark(key,"held")
        app=Host(board,rail(),"r",{})
        self.assertEqual(app.replay()[0]["state"],"held")

    def test_p03_graph_host_export(self):
        from graph import project
        from ledger import Ledger
        from host import Host
        board=Ledger(":memory:")
        key=board.begin("read","r")
        g=project(board.events())
        self.assertEqual(Host(board,rail(),"r",{}).export(g)["nodes"][0]["id"],key)

    def test_p04_host_entry(self):
        from ledger import Ledger
        from host import Host
        app=Host(Ledger(":memory:"),rail(),"r",{"digest":True})
        self.assertEqual(app.run("digest","abc")["result"],"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(app.run("shell","abc")["state"],"held")
