from pathlib import Path
import unittest
import numpy as np
from healing_receipts import follow, summarize
from test_optional_journeys import sample


def case(pressed=(0,),change=2,actual=True):
    before,_=sample()
    a=dict(room=np.zeros(8),map=np.ones(8),hp=np.full(8,10.),taken=np.zeros(8),interacting=np.full(8,-5),
           shield=np.zeros(8),before=np.arange(8)*100,end=np.arange(8)*100+75)
    if change is not None:
        a["hp"][change:]=20
    marks={0:before,1:before,3:dict(before,objectIds=[])}
    return follow(a,0,-5,list(marks),marks,list(pressed),8,1000,actual)


class SameUse(unittest.TestCase):
    def test_later_recovery(self):
        v=case()
        self.assertTrue(v["confirmed"])
        self.assertFalse(v["trace"]["1"]["linked"])
        self.assertTrue(v["trace"]["6"]["linked"])
        self.assertFalse(v["trace"]["120"]["complete"])
        self.assertEqual(v["proven_health"],2)

    def test_replacement(self):
        v=case(pressed=(0,1))
        self.assertIsNone(v["proven_health"])
        self.assertTrue(v["trace"]["6"]["increase"])
        self.assertTrue(v["trace"]["6"]["same_again"])

    def test_no_double_attribution(self):
        self.assertFalse(case(actual=False)["trace"]["6"]["linked"])
        z=case(change=None)
        self.assertFalse(z["trace"]["6"]["linked"])
        self.assertTrue(z["trace"]["6"]["gone"])
        self.assertEqual(summarize([case(),z])["durations"]["120"]["linked"],1)


if __name__=="__main__":
    unittest.main()
