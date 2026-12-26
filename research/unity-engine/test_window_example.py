from window_example import series,example
from unittest import TestCase

class WindowSample(TestCase):
    def test_observation_window(self):
        v=example();self.assertEqual(v['primary'],60)
        self.assertEqual(v['n_accepted'],3)
        self.assertEqual(v['summary']['60']['mean_gross_change'],0)
        self.assertEqual(v['summary']['60']['lower_gross'],2)
        self.assertEqual(v['summary']['180']['mean_gross_change'],39)
        self.assertEqual(v['first_positive_gross'],[32,165,77])
    def test_constant_intervals(self):
        self.assertEqual(series([[1,1,4,0],[3,5,4,2]],4),[(1,4,0),(1,4,0),(5,4,2),(5,4,2)])
    def test_no_invented_missing_periods(self):
        for x in ([],[[2,1,1,1]],[[1,0,0,0],[1,1,1,1]],[[1,0,.1,0],[3,1,2,3]]):
            with self.assertRaises(ValueError):series(x,2)
