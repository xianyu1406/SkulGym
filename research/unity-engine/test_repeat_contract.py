import unittest
from repeat_contract import HeldClock,uniform_clock

def device(inclusive=True):
    return HeldClock(keys=3,first=.5,interval=.25,precision='binary32',inclusive=inclusive)
class HeldTests(unittest.TestCase):
    def test_edge_and_rearm_from_event(self):
        h=device();self.assertFalse(h.step(1,0,2,0).predicted)
        b=h.step(1.5,2,2,2);self.assertEqual((b.equal,b.predicted,b.discrepancy),(2,2,0))
        self.assertEqual(h.step(2.125,2,2,0).discrepancy,2)
        self.assertEqual(h.deadlines[2],2.375)
        self.assertEqual(h.step(2.25,2,2,0).predicted,0)
        h.step(2.375,2,0,0);self.assertFalse(h.deadlines)
    def test_strict(self):
        h=device(False);h.step(0,0,3,0)
        self.assertEqual(h.step(.5,3,3,3).discrepancy,3)
        self.assertEqual(h.step(.75,3,3,3).discrepancy,0)
        self.assertEqual(h.step(1.,0,3,0).predicted,0)
        self.assertEqual(h.deadlines,{1:1.5,2:1.5})
    def test_unknown_initial(self):
        h=device();a=h.step(7.,1,3,1)
        self.assertEqual((a.discrepancy,a.unknown),(0,1))
        b=h.step(7.5,3,3,3);self.assertEqual((b.predicted,b.unknown),(2,1))
        c=h.step(8.,2,3,2);self.assertEqual((c.predicted,c.unknown),(2,0))
        self.assertEqual(h.step(8.5,3,0,4).discrepancy,4)
    def test_malformed(self):
        for v in [(0,0,-1,0),(0,0,8,1),(-1,0,0,0),(float('nan'),0,0,0),(.7,0,0,0)]:
            with self.assertRaises(ValueError):device().step(*v)
        h=device();h.step(2.,0,0,0)
        with self.assertRaises(ValueError):h.step(1.,0,0,0)
        with self.assertRaises(ValueError):h.step(2.,1,1,0)
        with self.assertRaises(ValueError):device().step(2**28,0,1,0)
        with self.assertRaises(ValueError):uniform_clock(1.,0,0,'last')
    def test_clock_variants(self):
        self.assertNotEqual(uniform_clock(4.,7,60,'each'),uniform_clock(4.,7,60,'binary64'))
        self.assertTrue(any(uniform_clock(4.,i,60,'each')!=uniform_clock(4.,i,60,'last')for i in range(300)))
        self.assertEqual(uniform_clock(1.,45,60,'last'),1.75)
        with self.assertRaises(ValueError):uniform_clock(.3,1,60,'last')
if __name__=='__main__':unittest.main()
