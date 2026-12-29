import unittest
from graph import project, encode, decode, atlas, trace, qualify, compare

def rows():
    return [dict(id="a",operation="read",state="returned",revision="r",parent=None,history=["proposed","authorized","attempted","returned"]),
            dict(id="b",operation="read",state="held",revision="r",parent="a",history=["proposed","held"])]

class Cases(unittest.TestCase):
    def test_p01_r16(self):
        g=project(rows())
        p=encode(g)
        self.assertEqual(decode(p),g)
        p["planes"]={}
        with self.assertRaises(ValueError): decode(p)

    def test_p02_r17(self):
        bundle=atlas(project(rows()))
        self.assertEqual(set(["legend.json","exchanges.csv"]).issubset(bundle),True)

    def test_p03_r18(self):
        self.assertEqual(trace(project(rows()),"b"),["b","a"])

    def test_p04_r19(self):
        self.assertEqual(qualify(project([]))["attained"],False)
        self.assertEqual(qualify(project(rows()))["attained"],False)

    def test_p05_r20(self):
        self.assertEqual(compare(project(rows()),project(rows()))["delta"],0)
        with self.assertRaises(ValueError): compare(project(rows()),project([dict(r,revision="s") for r in rows()]))
