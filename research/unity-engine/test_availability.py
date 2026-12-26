from unittest import TestCase
from availability_trial import pick,modify,DASH,np

class ShiftDesign(TestCase):
    def cases(self):
        ready=np.zeros(60,dtype=bool);ready[[14,33,34,56,59]]=True
        return ready,np.ones(60,dtype=bool),np.zeros(60,dtype=float),np.zeros(60,dtype=int),np.zeros(60,dtype='<i4')
    def test_both_sides_required(self):
        q=self.cases();self.assertEqual(pick(*q),[33,56])
        q[1][32]=False;q[2][56]=.00001
        self.assertEqual(pick(*q),[])
    def test_existing_dash_or_adjacent_command(self):
        q=self.cases();q[3][33]=1;q[4][59]=DASH
        self.assertEqual(pick(*q),[])
    def test_single_press(self):
        x=np.full(50,66,dtype='<i4')
        self.assertTrue(np.array_equal(modify(x,33,'idle'),x))
        for role,t in [('before',32),('ready',33)]:
            a=modify(x,33,role)
            self.assertEqual(np.flatnonzero(a!=x).tolist(),[t])
            self.assertEqual(int(a[t]^x[t]),DASH)
        x[32]|=DASH
        with self.assertRaises(RuntimeError):modify(x,33,'ready')
