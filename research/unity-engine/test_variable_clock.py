import unittest
from variable_clock import predict,region,verdict,inspect

class VariableSteps(unittest.TestCase):
    def test_previous_residual(self):
        changes=[(1.,1.)]*10+[(.25,.25),(.25,.25)]
        early=predict(.1,1.,changes);late=predict(.83,1.,changes)
        self.assertEqual(early,[1]*12);self.assertEqual(late[-2:],[4,1])
        self.assertEqual(region(1.,changes,late)['interval'],[.75,1.])
        self.assertEqual(verdict(.83,1.,[.75,1.]),'supported')
        self.assertEqual(verdict(.75,1.,[.75,1.]),'boundary')
        self.assertEqual(verdict(.74,1.,[.75,1.]),'different')
    def test_no_fitting(self):
        series=[(.5,1.),(.25,.25),(.5,.5)]
        a=inspect(.125,1.,series,[0,3,1]);b=inspect(.125,1.,series,[0,2,1])
        self.assertEqual(a['predicted_steps'],b['predicted_steps'])
        self.assertEqual(a['mismatch'],0);self.assertEqual(b['first'],1)
        self.assertEqual(region(1.,[(1.,1.)],[4])['first_incompatible'],0)
    def test_negative_input(self):
        with self.assertRaises(ValueError):predict(1.,1.,[(1.,1.)])
        with self.assertRaises(ValueError):predict(.5,1.,[(0.,0.)])
        with self.assertRaises(ValueError):region(1.,[(0.,1.)],[])
        with self.assertRaises(ValueError):region(1.,[(0.,1.)],[False])
        with self.assertRaises(ValueError):inspect(.0,1.,[(float('nan'),1.)],[1])
    def test_pause(self):
        self.assertEqual(predict(.1,1.,[(0.,1.),(0.,1.),(.5,1.),(.5,1.)]),[0,0,0,1])
if __name__=='__main__':unittest.main()
