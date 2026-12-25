from unittest import TestCase
import numpy as np
from live_budget import bracket,marks,paired_scores,inputs

class WorkloadChecks(TestCase):
    def test_no_interpolation(self):
        b=[[3,3,.52],[6,3,2.4],[9,3,2.8]]
        self.assertEqual(bracket([2,4],b),dict(index=2,lower=0.,upper=.52))
        self.assertEqual(bracket([3],b),dict(index=3,lower=.52,upper=2.4))
        self.assertIsNone(bracket([],b))
        with self.assertRaises(ValueError):bracket([9],b)
        with self.assertRaises(RuntimeError):bracket([5],[[3,3,1.],[6,1,2.]])
    def test_moment_observed(self):
        v=marks(np.array([0,9,11,64,4]),np.array([1,2,2,3,3]),[[2,2,2.],[5,3,6.]])
        self.assertEqual(v['fight_1']['index'],2)
        self.assertEqual(v['room_3']['index'],3)
        self.assertIsNone(v['fight_1000'])
        self.assertIsNone(v['room_5'])
    def test_missing_combat_not_dropped(self):
        rows=[dict(speed=1,inclusive=1,cpu_per_10k=1,ready_combat_inclusive=.1,rate=dict(fighting=.1),arm=k)
              for k in ('map','load','stock')for _ in range(2)]
        rows[1]['rate']['fighting']=0
        x=paired_scores(dict(a=rows))['map_load']
        self.assertIsNone(x['fighting']['result'])
        self.assertEqual(x['fighting']['zero_blocks'],['a'])
        self.assertEqual(x['speed']['result']['estimate'],1.)
    def test_frozen_stock(self):
        v=inputs('castle','stock','demo','extra')
        self.assertIn('auto',v)
        self.assertNotIn('--extra',v)
        self.assertNotIn('--tape',v)
        self.assertEqual(v[v.index('--threads')+1],'0')
