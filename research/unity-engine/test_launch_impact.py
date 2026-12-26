import unittest
from launch_impact import paired,sigsafe
def pair(a,b):
    def row(depth,active,other):
        return dict(case='motion',width=2,steps=12000,depth=depth,active=active,
            inclusive=active+other,rate=12000/active,cold=12000/(active+other),
            cpu_per10k=4.,p99=1200,peak=600,aggregate_peak=1200)
    return [row(k,*(a if k==1 else b))for k in (1,3,3,1)]
class TestLaunch(unittest.TestCase):
    def test_only_start(self):
        z=paired(pair((10,30),(10,15)))
        self.assertAlmostEqual(z['ratios']['rate'],1.)
        self.assertAlmostEqual(z['ratios']['cold'],1.6)
        self.assertEqual(z['reduced_seconds'],dict(active=0.,outside=15.,all=15.))
        self.assertIsNone(z['projected_crossover_units'])
    def test_opposing_effects(self):
        rows=pair((5,10),(6,7))
        z=paired(rows[1:2]+rows[3:]+rows[:1]+rows[2:3])
        self.assertEqual(z['projected_crossover_units'],3)
        self.assertEqual(z['reduced_seconds']['all'],2)
        self.assertEqual(z['reduced_seconds']['active'],-1)
    def test_unbalanced(self):
        v=pair((10,20),(10,10))
        with self.assertRaises(ValueError):paired(v[:2])
        with self.assertRaises(ValueError):paired(v[:2]*2)
        with self.assertRaises(ValueError):paired(v[:-1]+[v[-1]|dict(steps=11999)])
        with self.assertRaises(ValueError):paired(v[:-1]+[v[-1]|dict(cold=123)])
        with self.assertRaises(ValueError):paired(v[:-1]+[v[-1]|dict(inclusive=9)])
    def test_scope(self):
        spec=dict(placement='group',threads=1,separation=0)
        self.assertTrue(sigsafe(spec,1))
        self.assertFalse(sigsafe(spec,3))
        self.assertFalse(sigsafe(spec|dict(threads=2),1))
if __name__=='__main__':unittest.main()
