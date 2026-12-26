import unittest
from cohort_example import main as cohorts,reconstruct
from repeat_example import main as holds,compare
class Exchanges(unittest.TestCase):
    def test_held(self):
        d=holds()
        self.assertEqual((d['intervals'],d['events'],d['local']),(129,619,0))
        self.assertGreater(d['early_rounding'],0)
        self.assertNotEqual(d['alternate'],d['strict'])
    def test_invalid_observation(self):
        for events in ([-1],[0,0],[2,1],[40]):
            with self.assertRaises(ValueError):compare([[2.,3.,0,40,events]])
    def test_numerator(self):
        x=cohorts()
        self.assertGreater(x['overall']['usable'],0)
        self.assertLess(x['overall']['usable'],x['overall']['controls'])
        self.assertGreater(x['overall']['clients'],x['overall']['groups'])
        self.assertGreater(len(x['rates']),2)
        for v in x['rates'].values():
            self.assertAlmostEqual(v['1']['speed'],1.)
            for k,a in v.items():
                self.assertAlmostEqual(a['speed']/int(k),a['efficiency'])
    def test_incomplete(self):
        with self.assertRaises(ValueError):reconstruct([['demo',[[0,1,5,2,'short']],2,3,2]])
        with self.assertRaises(ValueError):reconstruct([['demo',[[0,1,5,2,'short'],[0,2,10,0,'done']],2,3,2]])
if __name__=='__main__':unittest.main()
