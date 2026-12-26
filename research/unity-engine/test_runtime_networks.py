from unittest import TestCase
from runtime_networks import np,validate_pair,combine,ROLES

class Timer(TestCase):
    def test_sum_rounding(self):
        c=np.array([1,7,0,3]);q=np.array([.1,.7,0.,.3],dtype='f4')
        self.assertTrue(validate_pair(c,q,11,11,10000000)['within_bound'])
        self.assertFalse(validate_pair(c,q,11,13,10000000)['within_bound'])
        with self.assertRaises(RuntimeError):validate_pair(c,q,10,11,10000000)
    def test_missing_and_zero_are_distinct(self):
        c=np.zeros(5,dtype='i4');v=np.zeros(5,dtype='f4')
        item=validate_pair(c,v,0,0,10000000)
        z=combine([dict(frames=5,seconds=.3,tag='demo',families={k:item for k in ROLES})],
               {key:[np.array([],dtype='f4')]for key in ROLES})
        self.assertEqual(z['entries'],0)
        self.assertIsNone(z['scope']['Impact']['active_input_us'])
        self.assertIsNone(z['scope']['Guard']['us_per_call'])
        v[3]=1.
        with self.assertRaises(RuntimeError):validate_pair(c,v,0,0,10000000)
