import unittest
from itertools import combinations
from interval_factor import summarize
class Comparisons(unittest.TestCase):
    def case(self,missing=False):
        roles=['reference','original','original','reference','logical','logical']
        rows=[];pairs=[]
        for i,arm in enumerate(roles):
            crossings=[]if missing and i==4 else [dict(seconds=10.,tick=200)]
            rows.append(dict(arm=arm,measurement=dict(frames=100,inclusive=20.,cpu=5.),resources=dict(peak_private=300),
              data=dict(seconds=8. if arm=='logical'else 16.,physics=80,game=1.,changed=5,boundary_gaps=0,
                 used=dict(paused=3,covered=6),crossings=crossings)))
        for i,j in combinations(range(6),2):
            pairs.append(dict(left=i,right=j,arms=[roles[i],roles[j]],joint=True,endpoint_differences=[],
                random=dict(post=dict(changes=0)),core=dict(common_prefix=100,groups={k:dict(changes=0)for k in ['clock','world','input']})))
        return dict(rows=rows[:4],summary=dict(comparisons=pairs[:6])),dict(rows=rows[4:],summary=dict(comparisons=pairs[6:]))
    def test_durations(self):
        y=summarize(*self.case())
        self.assertAlmostEqual(y['factor']['tick_rate'],2.)
        self.assertEqual(y['factor']['inclusive'],1.)
        self.assertEqual(len(y['traces']['reference_logical']),4)
        self.assertIsNone(summarize(*self.case(True))['factor']['seconds_first'])
    def test_pooled(self):
        x,y=self.case();x['summary']['comparisons'].pop()
        with self.assertRaises(Exception):summarize(x,y)
