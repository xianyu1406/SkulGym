import unittest
from press_service import resolve
from press_contract import audit,Press,alternative_times,single

class Recorded(unittest.TestCase):
    def test_legacy_warning_unchanged(self):
        self.assertEqual(resolve([None],{'within_errors':1})['within_errors'],1)
    def test_two_models_and_direct_evidence(self):
        origin=single(3.8031242)
        observed=audit([Press(i,0,alternative_times(origin,i,60)[1],j==1)for j,i in enumerate((61189,61219))],
            threshold=.5,precision='binary32',inclusive=False,origin=origin,frequency=60)
        x=resolve([observed],{'within':1,'within_errors':1})
        self.assertTrue(x['covered'])
        self.assertEqual(x['within_errors'],0)
        self.assertEqual(x['reconstructed_errors'],1)
        with self.assertRaises(RuntimeError):resolve([observed,None],{})
        with self.assertRaises(RuntimeError):resolve([observed],{'within':0})
    def test_incomplete_or_bad_does_not_pass(self):
        args=dict(threshold=.5,precision='binary32',inclusive=False,origin=1.,frequency=60)
        for stamp in (None,.5,1.25):
            x=audit([Press(0,0,1.,False),Press(30,0,stamp,False)],**args)
            report=resolve([x],{'within':1,'within_errors':0})
            self.assertEqual(report['within_errors'],1)
if __name__=='__main__':unittest.main()
