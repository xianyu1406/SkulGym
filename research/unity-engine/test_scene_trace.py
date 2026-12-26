import unittest
from scene_trace import HEAD,VISIT,verify,windows,first_difference

def data(change=False,broken=None,short=False):
    rows=[]
    def mark(k,n,u,frozen=0,missing=-1,p=2,loading=0):
        rows.append([k,n,u,u,loading,missing,frozen,p,len(rows)*100,1.,.99,22.,3.,4.,5.])
    mark(0,0,0);mark(1,0,0);mark(2,0,1);mark(6,0,2);mark(7,0,4);mark(8,0,4,missing=0)
    if change:mark(10,1,5,1,p=4,loading=1)
    mark(8,1,5,1,1,4 if change else 2,1)
    if change:mark(11,2,6)
    if not short:mark(8,2,6,missing=0)
    head=HEAD.pack(1,2 if short else 3,len(rows),1,int(change),int(change),4,1000)
    if broken is not None:broken(rows)
    return head+b''.join(VISIT.pack(*r)for r in rows)

class Events(unittest.TestCase):
    def test_valid(self):
        a,rows=verify(data(),True)
        b,other=verify(data(True),False)
        self.assertEqual(a['n'],3)
        self.assertEqual(b['writes'],1)
        self.assertEqual(a['loads'][0]['elapsed'],.1)
        self.assertEqual(b['loads'][0]['elapsed'],.2)
        self.assertEqual(a['first_state'],b['first_state'])
    def test_reject_bad_evidence(self):
        for i,j,v in [(4,0,9),(7,5,0),(7,6,0),(6,7,2),(7,2,8),(8,7,4),(0,9,float('nan'))]:
            with self.subTest(i=i,j=j,v=v),self.assertRaises(ValueError):
                verify(data(True,lambda a:a[i].__setitem__(j,v)),False)
        with self.assertRaises(ValueError):verify(data()[:-1],True)
        with self.assertRaises(ValueError):verify(data(True),True)
    def test_censored(self):
        sample,_=verify(data(short=True),True)
        self.assertIsNone(sample['loads'][0]['elapsed'])
        self.assertTrue(sample['loads'][0]['right_censored'])
    def test_prefix(self):
        self.assertEqual(0,first_difference([2],[1]))
        self.assertIsNone(first_difference([2],[2]))
        self.assertEqual(1,first_difference([2],[2,1]))
