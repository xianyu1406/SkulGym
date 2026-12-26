import unittest
from wait_elapsed import HEAD,ROW,validate

def tape(early=False,finish=True):
    data=[(0,0,0,.5,0.),(2,0,1,.5,1/60),(2,0,1,.5,1/60),(3,0,1,.5,1.)]
    if finish:
        n=29 if early else 32
        data+=[(2,0,n,.5,n/60),(3,0,n,.5,0.)]
    return HEAD.pack(1,10,45,len(data),1,0,0)+b''.join(ROW.pack(*z)for z in data)

class WaitHistory(unittest.TestCase):
    def test_boundary(self):
        v=validate(tape(),0.)
        self.assertEqual(v['releases'],1)
        self.assertEqual(v['predictions_wrong'],0)
        self.assertEqual(v['polls'],2)
        self.assertEqual(validate(tape(early=True),0.)['predictions_wrong'],1)
    def test_incomplete(self):
        v=validate(tape(finish=False),0.)
        self.assertEqual(v['incomplete'],1)
        self.assertEqual(v['releases'],0)
        self.assertIsNone(v['items'][0]['segments'][0]['released'])
    def test_evidence(self):
        with self.assertRaises(ValueError):validate(tape(),1.)
        with self.assertRaises(ValueError):validate(tape()[:-1],0.)
        with self.assertRaises(ValueError):validate(tape(),None)
        a=tape()
        with self.assertRaises(ValueError):validate(a[:-ROW.size]+ROW.pack(3,0,32,.5,4.),0.)
