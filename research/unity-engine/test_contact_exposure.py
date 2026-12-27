import unittest
from contact_exposure import before,fold
import numpy as np
class TestContactWindow(unittest.TestCase):
    def setUp(self):
        self.labels={0:'policy'}
        self.a={k:np.zeros(70)for k in ['room','requested','held','sampled','skull','footX','footY','why','invulnerable','dashCd']}
        self.a['sampled'][:]=262143
    def test_pre_action_only(self):
        self.a['requested'][54]=32;self.a['held'][54]=32
        self.assertIsNone(before(self.a,self.labels,54))
        z=before(self.a,self.labels,55)
        self.assertEqual(z['gap'],1);self.assertTrue(z['readback'])
        self.a['room'][55]=1
        self.assertIsNone(before(self.a,self.labels,55))
    def test_hold_and_span(self):
        self.a['requested'][0:4]=self.a['held'][0:4]=33
        self.assertEqual(before(self.a,self.labels,48)['gap'],48)
        self.assertIsNone(before(self.a,self.labels,49))
        self.a['sampled'][0]=0
        self.assertFalse(before(self.a,self.labels,48)['readback'])
    def test_multiple_callbacks(self):
        a=fold(['one|1|||Basic|0.00|True','two|2||effect|Basic|12.00|False'])
        self.assertEqual([x['amount']for x in a],[0,12])
        self.assertRaises(ValueError,fold,['broken'])
if __name__=='__main__':unittest.main()
