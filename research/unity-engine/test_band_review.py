import unittest,numpy as np
from band_review import assignments,collapse

class Counterbalance(unittest.TestCase):
    def test_band(self):
        for n in (6000,12000):
            x=assignments(n,0);y=assignments(n,1)
            self.assertEqual(x[:480:120].tolist(),[True,False,False,True])
            self.assertTrue(np.all(y!=x));self.assertEqual(x.sum(),n//2)
            self.assertTrue(np.all(x.reshape(-1,240).sum(axis=1)==120))
    def test_index_matched(self):
        x=np.arange(1200,dtype=float)+500
        m=assignments(1200,1)
        out=collapse(x-100*m,x-100*(~m),1)
        self.assertAlmostEqual(out['saved_us'],100)
        self.assertEqual(out['net_faster'],10)
        self.assertEqual(collapse(x,x,0)['gain'],0.)
    def test_missing_suffix(self):
        for n,k in [(0,0),(120,1),(239,0),(720,2)]:
            with self.assertRaises(ValueError):assignments(n,k)
        with self.assertRaises(RuntimeError):collapse([3,4],[3],0)

if __name__=='__main__':unittest.main()
