from phase_forecast import bound,headroom,check_actual
import unittest
class Profile(unittest.TestCase):
    def setUp(self):
        self.v=[dict(identity=str(i),workload='test',matched=True,width=n,depth=3,warnings=0,
          initial=dict(available=17000,free=18112,limit=41000),minimum_commit=9216,minimum_physical=10000,
          minimum_gpu=5000,minimum_os=19000,longest_sample_s=.31,page_change=0,
          lanes=[dict(identity=f'{i}/{j}',complete=True,title=602.,title_peak=619.,peak=817.)for j in range(n)])
          for i,n in enumerate((3,4,5,6,7,5)*2)]
    def test_extra(self):
        f=bound(self.v,3)
        self.assertEqual((f['clients'],f['instance'],f['old'],f['ceiling']),(60,1088,1152,1024))
        self.assertGreaterEqual(f['supplement'],2752+3*(f['old']-f['instance']))
        y=headroom(f,8,16640,17856,41000)
        self.assertEqual(y['physical_margin'],0);self.assertEqual(y['required_memory'],17856)
        self.assertTrue(check_actual(f,self.v)['supported'])
        self.v[0]['minimum_physical']=8000
        self.assertFalse(check_actual(f,self.v)['supported'])
    def test_insufficient(self):
        with self.assertRaises(ValueError):bound(self.v[1:],3)
        with self.assertRaises(ValueError):bound(self.v,1)
        for bad in (dict(identity='1'),dict(matched=False),dict(longest_sample_s=1.01),dict(page_change=1),
                    dict(workload='another'),dict(warnings=1)):
            with self.assertRaises(ValueError):bound([self.v[0]|bad]+self.v[1:],3)
    def test_unconfirmed(self):
        self.v[5]['lanes'][0]['complete']=False
        with self.assertRaises(ValueError):bound(self.v,3)
    def test_ready_and_after(self):
        for b in self.v:
            for x in b['lanes']:x.update(title=600,title_peak=615,peak=760)
        f=bound(self.v,3)
        self.assertEqual(f['instance'],960)
        self.assertGreaterEqual(f['supplement'],2752+3*128)
        with self.assertRaises(ValueError):headroom(f|dict(supplement=2752),8,17000,18000,41000)
if __name__=='__main__':unittest.main()
