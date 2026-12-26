import unittest, numpy as np
from actor_review import FIELDS,inspect_updates,spans

def sample(n=90):
    v={k:np.zeros(n)for k in FIELDS};t=np.arange(n)
    v.update(tick=t,unity=t+3,unityAfter=t+4,fixed=t+100,fixedAfter=t+101,bind=t+3,
       requested=t*0+2,held=t*0+2,sampled=t*0+262143,before=t*100,end=t*100+90,
       work=t*0+90,planning=t*0+30,journal=t*0+10,reading=t*0+25,scale=t*0+1)
    return v

class ActorMeasurement(unittest.TestCase):
    def test_scope(self):
        m=sample();q=inspect_updates(m,1000,m['requested'])
        self.assertEqual(q['fixed_steps'],90)
        self.assertTrue(q['verified'])
        self.assertEqual(q['unblocked_static_with_input']['longest'],89)
        m['held'][3]=1
        self.assertFalse(inspect_updates(m,1000,m['requested'])['verified'])
    def test_wrong_call(self):
        m=sample();m['unity'][4]+=1
        with self.assertRaises(RuntimeError):inspect_updates(m,1000,m['requested'])
        m=sample();m['journal'][0]+=38
        with self.assertRaises(RuntimeError):inspect_updates(m,1000,m['requested'])
    def test_static(self):
        self.assertEqual(spans(np.ones(5,dtype=bool))['longest'],5)
        self.assertEqual(spans(np.zeros(7,dtype=bool))['windows'],[])
