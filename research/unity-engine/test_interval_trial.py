import unittest
import numpy as np
from interval_trial import clock_records

class ClockScope(unittest.TestCase):
    def test_exact_calls(self):
        raw=[(4,0,.1),(5,0,.0003),(5,1,.0003),(6,2,.2),(7,1,.3)]
        expected=[(4,0,.1),(5,0,float(np.float32(1/60))),(5,1,float(np.float32(1/60))),(6,2,.2),(7,1,.3)]
        self.assertEqual(clock_records(raw,raw,5,2,False),0)
        self.assertEqual(clock_records(raw,expected,5,2,True),2)
        with self.assertRaises(Exception):clock_records(raw,expected,5,2,False)
        with self.assertRaises(Exception):clock_records(raw,expected[1:],5,2,True)
    def test_scope(self):
        q=[(4,1,.02)]
        with self.assertRaises(Exception):clock_records(q,[(4,2,.02)],4,3,False)
        with self.assertRaises(Exception):clock_records(q,[(4,1,float('nan'))],4,3,True)

class Boundaries(unittest.TestCase):
    def test_timeline(self):
        from interval_trial import random_boundaries,rng_changes
        import struct
        z=b''.join(struct.pack('<3i4q',10+i+s,i,s,1,2,3,4+i+s)for i in range(5)for s in range(2))
        data=dict(tick=np.arange(5),unity=np.arange(5)+10,unityAfter=np.arange(5)+11)
        arr=random_boundaries(z,data);b=arr.copy();b[2,1,3]+=1
        q=rng_changes(arr,b)
        self.assertEqual(q['pre']['changes'],0)
        self.assertEqual(q['post'],dict(first=2,changes=1))
        with self.assertRaises(Exception):random_boundaries(z[:-8],data)
        with self.assertRaises(Exception):random_boundaries(z,dict(data,unity=np.arange(5)+11))
