import unittest
from host import Host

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

class Sink:
    def __init__(self):
        self.steps=[]
    def begin(self,*a,**kw):
        self.steps.append("proposed")
        return str(len(self.steps))
    def mark(self,key,state,**kw):
        self.steps.append(state)
    def events(self):
        return []

def app(**kw):
    return Host(Sink(),rail(),"r",{"digest":True,"length":"counsel"},**kw)

def yes(q):
    return dict(ticket=q["ticket"],value=dict(move="continue",conflicts=[],reason="read",expected="count",alternative="hold",next_trigger="return"))

class Cases(unittest.TestCase):
    def test_p01_r02(self):
        h=app()
        self.assertEqual(h.run("digest","abc")["state"],"returned")
        self.assertEqual(h.ledger.steps,["proposed","authorized","attempted","returned"])

    def test_p02_r03(self):
        self.assertEqual(app(counsel=yes).run("length","abc")["result"],3)
        self.assertEqual(app().run("length","abc")["state"],"held")

    def test_p03_r04(self):
        h=app()
        self.assertEqual(h.run("compare","plan.json")["state"],"held")
        self.assertEqual(h.ledger.steps,["proposed","held"])

    def test_p04_r05(self):
        h=app()
        x=h.run("digest","abc")
        y=h.run("digest","abd")
        self.assertEqual(len({x["binding"],y["binding"]}),2)

    def test_p05_r06(self):
        self.assertEqual(app().run("brand-new","echo 1")["state"],"held")

    def test_p06_r07(self):
        self.assertEqual(app().rpc({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"digest","arguments":{"payload":"abc"}}})["id"],1)

    def test_p07_r13(self):
        h=app()
        self.assertEqual(h.replay(),[])
        self.assertEqual(h.ledger.steps,[])

    def test_p08_r22(self):
        h=app()
        self.assertEqual(h.run("digest","plan.json",required="execute-browser")["state"],"held")
        self.assertEqual(h.run("digest","plan.json",required="digest")["state"],"returned")

    def test_p09_r23(self):
        self.assertEqual(app().run("digest","")["result"],"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_p10_r24(self):
        h=app()
        self.assertEqual(h.run("shell","echo hi")["state"],"held")
        self.assertEqual(h.run("digest",{"cmd":"shell"})["state"],"held")
