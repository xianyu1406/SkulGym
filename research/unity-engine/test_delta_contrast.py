import unittest,struct,numpy as np
from pathlib import Path
from tempfile import TemporaryDirectory
from delta_contrast import validate_interval_log,clipped
from async_wait_review import pack
from poll_transfer import natural_gear

class IntervalTests(unittest.TestCase):
    def test_first_replacement(self):
        self.assertEqual(natural_gear([[0,'old','',0],[1,'old','',1],[2,'','',1],[4,'fresh','old',1]]),[4,'fresh'])
        self.assertIsNone(natural_gear([[0,'old','',0],[1,'old','',1]]))
    def test_interval(self):
        z=np.asarray([.014,.015,.016],dtype='<f4')
        with TemporaryDirectory()as d:
            t=Path(d)/'feed.bin'
            t.write_bytes(struct.pack('<iiiifif',2,3,1,4,float(z[0]),2,float(z[1])))
            self.assertEqual(validate_interval_log(t,z,2,'recorded',7)['in_span'],6)
            for n,mode,num in [(2,'fixed',7),(3,'recorded',7),(2,'recorded',6)]:
                with self.assertRaises(RuntimeError):validate_interval_log(t,z,n,mode,num)
    def test_missing_suffix(self):
        class Track:
            def __init__(self,a):self.val=np.array(a);self.num=len(a)
            def __call__(self,name):return self.val
        a=clipped(Track([1,2,3,4]),Track([1,2,9]),['x'])
        self.assertEqual(a,dict(first=2,frac=.5,missing=1))
    def test_demand_groups(self):
        out=pack([(2,0,10),(3,0,30),(4,1,60),(4,0,61),(8,0,90)],1000)
        self.assertEqual([q['pending']for q in out],[2,1,1])
        self.assertTrue(out[0]['complete'])
        self.assertFalse(out[-1]['complete'])
