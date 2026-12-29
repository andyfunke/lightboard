import unittest
from ledger import Ledger

import json
from concurrent.futures import ThreadPoolExecutor

def example():
    b=Ledger(":memory:")
    k=b.begin("read","r")
    b.mark(k,"authorized")
    b.mark(k,"attempted")
    b.mark(k,"returned",result="value")
    return b,k

class Cases(unittest.TestCase):
    def test_p01_r01(self):
        b=Ledger(":memory:")
        self.assertEqual(b.events(),[])

    def test_p02_r08(self):
        b,k=example()
        with self.assertRaises(ValueError): b.consume(k,"wrong","reader",len)
        self.assertEqual(b.consume(k,"value","reader",len),5)
        self.assertEqual(b.events()[0]["state"],"consumed")

    def test_p03_r09(self):
        b,k=example()
        self.assertEqual(b.events()[0]["state"],"returned")

    def test_p04_r10(self):
        b=Ledger(":memory:")
        with ThreadPoolExecutor(4) as pool:
            ids=list(pool.map(lambda _:b.begin("read","r"),range(8)))
        self.assertEqual(len(set(ids)),8)
        self.assertEqual(len(b.events()),8)

    def test_p05_r11(self):
        b,k=example()
        j=b.begin("write","r")
        b.mark(j,"authorized")
        b.mark(j,"attempted")
        self.assertEqual(b.pending(),[j])
        with self.assertRaises(ValueError): b.mark(j,"attempted")

    def test_p06_r12(self):
        b,k=example()
        self.assertEqual(b.events()[0]["history"],["proposed","authorized","attempted","returned"])
        self.assertEqual(len(b.events()),1)

    def test_p07_r14(self):
        b=Ledger(":memory:")
        self.assertEqual(b.coverage()["external"],"unknown")

    def test_p08_r15(self):
        b=Ledger(":memory:")
        k=b.begin("read","r",payload="canary-token")
        self.assertEqual(json.dumps(b.events()).count("canary-token"),0)

    def test_p09_r21(self):
        b,k=example()
        with self.assertRaises(ValueError): b.mark(k,"authorized")
        self.assertEqual(len(b.events()),1)
