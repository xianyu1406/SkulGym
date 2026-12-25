from unittest import TestCase
from common_work import complete_interval,caps,contrasts

class PairedWork(TestCase):
    def test_permutation(self):
        values=[1.,1.7,.65,2.,.4,1.3]
        q=complete_interval(values)
        self.assertEqual(q['draws'],46656)
        self.assertEqual(q,complete_interval(values[::-1]))
        self.assertIsNone(complete_interval([None,1.]))
    def test_finite_batch(self):
        self.assertEqual(caps([4000,5055,2672]),1920)
        with self.assertRaises(RuntimeError):caps([550,4400])
    def test_no_extrapolation(self):
        one=[dict(f1000=dict(lower=2.,upper=3.)),dict(f1000=dict(lower=4.,upper=5.))]
        two=[dict(f1000=dict(lower=5.,upper=6.))]
        self.assertEqual(contrasts(one,two),[-3.,-1.])
        self.assertIsNone(contrasts(one,[dict(f1000=None)]))
