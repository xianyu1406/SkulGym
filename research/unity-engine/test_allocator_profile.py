import unittest
from allocator_profile import extract,summarize,M
class Allocator(unittest.TestCase):
    def setUp(self):
        self.a=dict(room=1,tick=0,allocated=100*M,reserved=120*M,unused=20*M,monoUsed=15*M,monoHeap=18*M,managed=15*M,gc=20)
        self.b=self.a|dict(tick=120,gc=21,allocated=115*M,unused=5*M)
    def test_maxima_not_additive(self):
        x=extract([self.a,self.b],240)
        self.assertEqual(x['capacity_gap'],0)
        self.assertEqual(x['min_unused'],5)
        self.assertGreater(x['allocated']+x['unused'],x['reserved'])
        self.assertFalse(x['pools_changed']);self.assertEqual(x['gc'],1)
        self.assertTrue(extract([self.a,self.b|dict(reserved=125*M,unused=10*M)],240)['pools_changed'])
    def test_rejection(self):
        for d in (dict(tick=121),dict(room=2),dict(gc=0),dict(allocated=121*M),dict(monoHeap=14*M)):
            with self.assertRaises(ValueError):extract([self.a,self.b|d],240)
    def test_same_source_allowed_different_processes(self):
        row=extract([self.a,self.b],240)|dict(label='sample',case='work',slot=1,source='src',peak=333)
        self.assertEqual(summarize([row,row|dict(slot=2)])['work']['processes'],2)
        with self.assertRaises(ValueError):summarize([row,row])
if __name__=='__main__':unittest.main()
