from unittest import TestCase
from sampling_contract import Interval,PollFrame,aggregate,check_pacing
from dataclasses import replace
import math

class StreamCoverage(TestCase):
    def test_overlap_and_idle(self):
        q=Interval(1,0,0.,4.,400,130,440,6.,'budget')
        r=replace(q,lane=2,start=2.,end=5.,outcome='death')
        u=replace(q,index=1,start=7.,end=9.)
        x=aggregate([u,r,q],2,10.)
        self.assertEqual((x['seconds'],x['inside_idle']),(9.,2.))
        self.assertAlmostEqual(x['overlap'],2/9)
        self.assertAlmostEqual(x['control_rate'],1200/9)
        self.assertEqual(x['outer_usable'],39.)
        self.assertEqual(x['outcomes']['death'],1)
        self.assertEqual(x['steps'],1320)
        self.assertEqual(x['speed'],2.)
    def test_sparse_cannot_pass(self):
        q=Interval(1,0,0.,4.,400,130,440,6.,'bounded')
        for r in [replace(q,index=2),replace(q,lane=4),replace(q,end=math.nan),replace(q,eligible=401),replace(q,outcome='')]:
            with self.assertRaises(ValueError):aggregate([r],1)
        with self.assertRaises(ValueError):aggregate([q,replace(q,index=1)],1)
        with self.assertRaises(ValueError):aggregate([q],2)
        with self.assertRaises(ValueError):aggregate([q],1,2.)
        x=aggregate([replace(q,eligible=None,steps=None,engine_time=None)],1)
        self.assertIsNone(x['speed']);self.assertIsNone(x['steps']);self.assertIsNone(x['usable_rate'])
    def test_pacing(self):
        z=[PollFrame(0,2,False,False,0.),PollFrame(1,3,True,True,.013),PollFrame(2,0,False,True,.009)]
        a=check_pacing(z,True)
        self.assertTrue(a['observed_ok'])
        self.assertEqual(a['extra_ticks'],1)
        self.assertEqual(a['extra_s'],.009)
        self.assertEqual(check_pacing(z,False)['conflicts'],[2])
        self.assertEqual(check_pacing([replace(z[0],applied=True)],True)['conflicts'],[0])
        self.assertEqual(check_pacing([z[0],replace(z[1],unresolved=None),z[2]],True)['unknown'],[2])
        with self.assertRaises(ValueError):check_pacing([z[0],z[2]],True)
