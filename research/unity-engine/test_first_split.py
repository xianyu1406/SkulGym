import unittest,numpy as np
from first_split import locate
class TraceFixture:
    def __init__(self,n=5):
        self.num=n;self.spec={'case':1};self.arr={}
    def __call__(self,k):
        return self.arr.setdefault(k,np.zeros(self.num))
class Direction(unittest.TestCase):
    def test_pre_and_post_sample(self):
        a=TraceFixture();b=TraceFixture()
        b('damage')[2]=10;b('randomA')[2]=5
        v=locate(a,b)
        self.assertEqual((v['first'],v['where'],v['observable']['edge']),(2,'rng','before'))
        self.assertFalse(v['observable']['rng_before_equal'])
        b('randomA')[2]=0;b('randomA')[3]=1
        v=locate(a,b)
        self.assertEqual((v['first'],v['where'],v['observable']['edge']),(2,'combat','after'))
        self.assertTrue(v['observable']['rng_before_equal'])
    def test_label_only(self):
        a=TraceFixture();b=TraceFixture()
        b('inputRepeat')[0]=10;b('inputDouble')[2]=22
        self.assertIsNone(locate(a,b)['first'])
        b('hp')[2]=1
        v=locate(a,b)
        self.assertTrue(v['ancillary_precedes']['repeat'])
        self.assertFalse(v['ancillary_precedes']['double'])
        self.assertIsNone(v['issued_or_delivered'])
    def test_short_tail(self):
        self.assertEqual(locate(TraceFixture(4),TraceFixture(5))['where'],'shorter tail')
    def test_masked_origin(self):
        a=TraceFixture();b=TraceFixture()
        b('fixed')[:]=8;b('fixedNext')[:]=8
        self.assertEqual(locate(a,b)['where'],'no projected split')
        b('fixedNext')[1]=10
        self.assertEqual(locate(a,b)['where'],'physics')
    def test_multiple_flags(self):
        a=TraceFixture();b=TraceFixture()
        b('held')[1]=64;b('hp')[2]=9;b('vx')[2]=3
        v=locate(a,b)
        self.assertEqual(v['issued_or_delivered'],1)
        self.assertEqual(v['where'],'health+position')
if __name__=='__main__':unittest.main()
