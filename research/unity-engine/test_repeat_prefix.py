import unittest
from collections import Counter
from repeat_prefix import order,signature,marker,difference,np,summary
class Repeats(unittest.TestCase):
    def test_balanced(self):
        s=order()
        self.assertEqual(Counter(s),{('tree','A'):2,('tree','B'):2,('late','A'):6,('late','B'):6})
        for case in ('tree','late'):
            x=[arm for c,arm in s if c==case]
            self.assertTrue(all(x[i]!=x[i+1]for i in range(0,len(x),2)))
            self.assertEqual(x[::2].count('A'),len(x)//4)
    def test_before(self):
        a=dict(rng=np.arange(5.)[:,None],keys=np.zeros((5,2)))
        b=dict(rng=a['rng'].copy(),keys=-a['keys'])
        self.assertEqual(signature(a,5),signature(b,5));self.assertIsNone(marker(difference(a,b)))
        b['rng'][3,0]+=1
        self.assertEqual(signature(a,3),signature(b,3))
        self.assertNotEqual(signature(a,4),signature(b,4))
        self.assertEqual(marker(difference(a,b)),3)
    def test_summary(self):
        r=dict(case='late',arm='A',prefix='x',complete='y',first_original=4)
        pairs=[dict(case='late',arms='AA',first=3,equivalent=False,changes=dict(combat=True))]
        v=summary([r,r|dict(prefix='other')],pairs,4)
        self.assertEqual(v['late']['A']['before'],0)
        self.assertEqual(v['late']['pairs']['AA']['before'],1)
        self.assertEqual(v['late']['pairs']['AA']['different_keys'],0)
if __name__=='__main__':unittest.main()
