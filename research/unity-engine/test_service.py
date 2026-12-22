from unittest import TestCase
from service_review import trend,window
from block_review import interval
class Timing(TestCase):
    def test_wall_and_monotonic(self):
        old=dict(begun=4,finished=10)
        self.assertEqual(window(old),(4,10))
        self.assertEqual(window(dict(old,monotone_begin=1,monotone_end=8)),(1,8))
        self.assertEqual(trend([(1,2)]),{})
        self.assertEqual(trend([(1,2),(1,3)]),{})
        self.assertAlmostEqual(trend([(1,10),(61,20),(121,30)])['slope_per_minute'],10.)
    def test_ratio(self):
        self.assertEqual(interval([1.1])['interval'],None)
        self.assertAlmostEqual(interval([.5,2.])['estimate'],1.)
        self.assertEqual(interval([1.,1.,1.])['interval'],[1.,1.])
