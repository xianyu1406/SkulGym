from panel_effect import ci,effect,row_times
import unittest,math
import numpy as np

class Rows:
    frequency=1000
    num=3
    def __call__(self,key):
        return np.array({'stamp':[100,300,600],'endstamp':[250,550,880]}[key])

class PairedTiming(unittest.TestCase):
    def test_orders(self):
        v=['original','geometry','geometry','original']
        self.assertAlmostEqual(effect([1.,3.,12.,4.],v),3.)
        self.assertAlmostEqual(effect([1.,3.,12.,4.],[v[1],v[0],v[0],v[1]]),1/3)
        with self.assertRaises(RuntimeError):effect([1,2],['original','geometry'])
    def test_censored(self):
        self.assertAlmostEqual(row_times(Rows(),2),2/.45)
        with self.assertRaises(RuntimeError):row_times(Rows(),4)
    def test_aggregate(self):
        self.assertIsNone(ci([]))
        self.assertIsNone(ci([4])['interval'])
        self.assertAlmostEqual(ci([.25,4])['point'],1)
        self.assertEqual(ci([-.5,.5],False)['point'],0.)
        self.assertEqual(ci([3.,5.]),ci([3.,5.]))

if __name__=='__main__':unittest.main()
