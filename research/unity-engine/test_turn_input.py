import unittest
import numpy as np
from turn_input import masks,roles,outcome

class Turn(unittest.TestCase):
    def test_actor(self):
        x=np.arange(90,dtype='<i4');t=33
        for k in range(4):
            for d in (-1,1):
                off=masks(x,t,d,k,False)
                on=masks(x,t,d,k,True)
                self.assertTrue(np.array_equal(on[:t-k],x[:t-k]))
                self.assertEqual(np.flatnonzero(on!=off).tolist(),[t])
                self.assertEqual(int(on[t]^off[t]),32)
                self.assertTrue(np.all(off[t-k:t+1]==(1 if d==-1 else 2)))
                self.assertEqual(on[t+1:].tolist(),[0]*12)
        self.assertEqual(x.tolist(),list(range(90)))
    def test_plan(self):
        self.assertEqual(len(roles(['x','y'],True)),32)
        self.assertEqual([r['case']for r in roles(['x','y'],False)],['x','y','y','x'])
        self.assertEqual(len(roles(['x'],True)),16)
    def test_edges(self):
        from turn_input import NATIVE
        a={k:np.zeros(25) for k in NATIVE}
        a['root'][11:]=-.8
        a['body'][:]=1
        a['running'][6]=1
        q=outcome(a,lambda k:np.arange(25),5,-1)
        self.assertEqual(q['displacement']['root'],[0,.8,.8])
        self.assertEqual(q['start']['running'],1)
        self.assertIsNone(q['start']['evading'])
        self.assertEqual(q['change']['damage'],12)
