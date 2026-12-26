import unittest
from direction_trial import parse_calls
from double_exposure import count
import numpy as np

def rows(x):
    return ['first left right unbound invalid','15 1 1 0 0','tick axis lag reads positive',*x]
class TestDirection(unittest.TestCase):
    def test_precise(self):
        held=np.array([0,1,0,0,2])
        z,r=parse_calls(rows(['1 0 0 3 3','1 0 1 1 1','1 1 0 2 0']),15,5,held)
        self.assertEqual(z['calls'],6)
        self.assertEqual(z['flagged'],2)
        self.assertEqual(z['conflicts'],0)
        self.assertEqual(r[1,0]['calls'],4)
        self.assertEqual(z['locations'],2)
        self.assertEqual(z['flagged_with_read'],1)
    def test_invalid(self):
        for records in (['1 2 0 2 1'],['1 0 0 1 1','1 0 0 1 1'],['4 0 0 1 0'],['1 0 1 1 3']):
            with self.assertRaises(RuntimeError):parse_calls(rows(records),15,4,[0,1,0,0])
        z,_=parse_calls(rows(['1 0 0 3 1']),15,3,[0,1,0])
        self.assertEqual(z['conflicts'],2)
    def test_clock(self):
        p=np.zeros(31,dtype=int);p[[0,30]]=1;t=p*0
        z=count(p,t,t,1.,[1.])['counts']
        self.assertEqual((z['pairs'],z['at30'],z['local_errors']),(1,1,0))
        t[-1]=1
        self.assertEqual(count(p,t,t,1.,[1.])['counts']['local_errors'],1)
if __name__=='__main__':unittest.main()
