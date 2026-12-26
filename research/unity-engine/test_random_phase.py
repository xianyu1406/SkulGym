"""Edge chronology and coverage. No runtime access."""
import numpy as np
import unittest
from random_phase import decode

class RngWindow(unittest.TestCase):
    def setUp(self):
        self.m=np.array([[0,0,-1,-1,1,2,3,4],[0,1,1,2,4,5,6,7],[0,2,2,2,4,5,6,7],
                         [1,0,2,2,4,5,6,7],[1,2,2,2,4,5,6,7]])
    def read(self,m):
        return decode(m,2,['a','b','c'],np.array([[1,2,3,4],[4,5,6,7]]))
    def test_edge(self):
        ev,count,gaps,_=self.read(self.m)
        self.assertEqual(ev[0],[('b',(4,5,6,7))])
        self.assertEqual(count,{'b':1})
        self.assertEqual(len(gaps),0)
    def test_unseen_interval(self):
        self.m[1:3,4]=99
        _,_,gaps,_=self.read(self.m)
        self.assertEqual(gaps.tolist(),[0])
    def test_malformed(self):
        for i,j,v in [(0,4,7),(4,1,0),(2,5,15),(2,0,1),(1,3,3),(0,1,2)]:
            q=self.m.copy();q[i,j]=v
            with self.assertRaises(RuntimeError):self.read(q)
        q=self.m.copy();q[1:3,4:]=q[0,4:]
        with self.assertRaises(RuntimeError):self.read(q)
if __name__=='__main__':unittest.main()
