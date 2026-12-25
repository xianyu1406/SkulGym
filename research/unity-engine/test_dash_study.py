import unittest
from dash_effect import suppress,eligible,effect,matches,DASH,summary
import numpy as np

class LocalEffects(unittest.TestCase):
    def test_remove_one_held_bit_only(self):
        u=np.array([0,34,98,2,32,0],dtype='<i4')
        v,stop=suppress(u,1)
        self.assertEqual(stop,3)
        self.assertEqual(v.tolist(),[0,2,66,2,32,0])
        self.assertEqual(u[2],98)
        with self.assertRaises(RuntimeError):suppress(u,2)
    def test_no_future_selection(self):
        n=2400;v=np.ones(n,dtype='i4')
        ok=eligible(v,v*11,v*DASH,v,v*0,v*DASH)
        self.assertEqual(np.flatnonzero(ok)[[0,-1]].tolist(),[30,2220])
        for p in [eligible(v*0,v*11,v*DASH,v,v*0,v*DASH),eligible(v,v*3,v*DASH,v,v*0,v*DASH),
                  eligible(v,v*11,v*DASH,v,v,v*DASH),eligible(v,v*11,v*DASH,v,v*0,v*0)]:
            self.assertFalse(p.any())
    def test_action_boundary(self):
        z=dict(n=24,first_prior=None,first_post=12)
        self.assertTrue(matches(z,13,True))
        self.assertFalse(matches(z,13))
        self.assertFalse(matches(dict(z,first_prior=12),13,True))
        self.assertFalse(matches(dict(z,n=12),13,True))
    def test_signs(self):
        x=dict(taken=1,hp=-1,gross=2,skill=1,dash=5,basic=2)
        y=dict(taken=3,hp=-3,gross=4,skill=0,dash=0,basic=6)
        self.assertEqual(effect(x,y),dict(avoided=2,hp=2,gross=-2,skill=1,dash=5,basic=-4))
    def test_no_eligible_opportunities(self):
        r=summary({'run':dict(checked=False,context=dict(selected={'index':None}))})
        self.assertEqual(r['totals']['assigned'],1)
        self.assertIsNone(r['windows']['60']['mean'])
if __name__=='__main__':unittest.main()
