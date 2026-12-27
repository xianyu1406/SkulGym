import unittest
import numpy as np
from resident_windows import aggregate, examine, loss, MIB

class ResidentWindows(unittest.TestCase):
    def rows(self):
        def sample(i,p,h,j,r):
            return dict(room=r,tick=i,private=p*MIB,high=h*MIB,gc=j,
                        managed=0,used=0,allocated=0,reserved=0,unused=0)
        return [sample(0,200,220,3,1),sample(2,240,260,4,1),sample(4,230,310,4,2)]
    def test_unseen(self):
        a,b,c=self.rows()
        self.assertEqual(loss(a,b),(40*MIB,20*MIB))
        self.assertEqual(loss(b,c),(50*MIB,50*MIB))
        with self.assertRaises(ValueError):loss(c,b)
    def test_label_and_partition(self):
        a=dict(map=[1,1,1,0],room=[1,1,1,1],roomAfter=[1,1,1,2],tick=[0,1,2,3],
               before=[0,5,10,15],end=[4,9,14,19],work=[4]*4,reading=[1]*4,
               planning=[1]*4,journal=[1]*4)
        a={k:np.array(v)for k,v in a.items()}
        labels={0:"",1:"A"}
        r=examine(a,1000,labels,self.rows())
        self.assertEqual(r['groups']['loading']['n'],2)
        self.assertEqual(r['groups']['not_loading_gc']['n'],2)
        self.assertEqual(r['groups']['loading']['unseen_mib'],50)
        self.assertEqual(r['groups']['all']['high_mib'],90)
        self.assertAlmostEqual(sum(r['census'].values()),.019)
        self.assertAlmostEqual(r['census']['between'],.003)
        a['planning'][0]=33
        with self.assertRaises(ValueError):examine(a,1000,labels,self.rows())
    def test_missing(self):
        with self.assertRaises(ValueError):aggregate([])
        with self.assertRaises(ValueError):aggregate([dict(a=0,b=10),dict(a=11,b=12)])
if __name__=='__main__':unittest.main()
