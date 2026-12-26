import unittest
import numpy as np
from width_trials import schedule,releasing,equal,admission,aggregate,Guard,steady

class ScalingTests(unittest.TestCase):
    def test_order(self):
        self.assertEqual([a[2]for a in schedule('fixed')],[1,2,3,4,4,3,2,1])
        a=schedule('auto',3)
        self.assertEqual([x[2]for x in a[:6]],[1,2,3,3,2,1])
        self.assertEqual([x[2]for x in a[6:]],[3,2,1,1,2,3])
        self.assertEqual(schedule('long',2,2)[2],['castle',120000,2])
        with self.assertRaises(RuntimeError):schedule('long',2,3)
        with self.assertRaises(RuntimeError):schedule('fixed',5)
    def test_cross_worker(self):
        def fake():return {k:np.zeros((10,2))for k in ('commands','state','rng','steps','suggested')}
        a=fake()
        self.assertEqual(releasing('fixed',1,False,False,[a],None),'admit')
        with self.assertRaises(RuntimeError):releasing('fixed',2,False,False,[a,a],None)
        for name in a:
            b=fake();b[name][5,1]=.00001
            self.assertEqual(equal(a,b)['issues'][name],{'count':1,'first':5})
            self.assertEqual(releasing('fixed',2,False,False,[b,b],a),'replay')
            self.assertEqual(releasing('fixed',2,False,False,[a,b],a),'replay')
        b['state']=b['state'][:-1]
        self.assertFalse(equal(a,b)['aligned'])
        self.assertEqual(releasing('auto',1,False,True,[],None),'quality')
        self.assertEqual(releasing('auto',2,True,False,[],None),'reserve')
    def test_boundaries(self):
        sample=dict(free=14848,available=13056,limit=40806,system_disk=16000,storage={'E':10000},gpu_free=4096,page_total=8837,cpu=30)
        def check(n=4,s=512,**kwargs):return admission({**sample,**kwargs},Guard(),n,s,256,'E')['causes']
        self.assertEqual(check(),[])
        self.assertIn('reserve swing',check(available=13055))
        self.assertIn('reserve swing',check(free=14847))
        self.assertIn('reserve swing',check(4,1408))
        self.assertIn('commit',check(available=12543))
        self.assertIn('reserve swing',check(1,1408,available=7700))
        self.assertIn('logging',check(storage={'E':7167}))
        self.assertIn('system_disk',check(system_disk=12287))
        self.assertIn('host activity',check(cpu=56))
        self.assertIn('vram',check(gpu_free=2500))
    def test_steady(self):
        def inspect(data):
            x=iter(data)
            def probe():
                v=next(x)
                return dict(ok=v>0,survey=dict(readings=[dict(facts=dict(page_total=abs(v)))]))
            return steady(lambda:None,probe,len(data),2)
        r=inspect([5,-5,5,5])
        self.assertEqual((r['qualified'],len(r['history'])),(True,3))
        self.assertFalse(inspect([5,-5,5])['qualified'])
        q=inspect([5,6,6])
        self.assertTrue(q['page_change'])
        self.assertFalse(q['qualified'])
        with self.assertRaises(RuntimeError):inspect([5]*13)
    def test_aggregate(self):
        baseline=dict(case='castle',inputs=1000,flagged=False,peak=840,live_peak=811,stats={'minimum':{'free':8100,'available':5000}},
            real_progress=9,cpu=32,mean=1600,p95=3000,p99=4000,overlap=1.,inclusive_hz=20,combat_hz=0,combat_inclusive=0)
        def row(n,y):return dict(baseline,n=n,control_hz=y)
        a=aggregate([row(1,100),row(1,400),row(2,380),row(2,380)])['castle']
        self.assertAlmostEqual(a[2]['efficiency'],.95)
        self.assertIsNone(a[2]['combat_gain'])
        self.assertIsNone(aggregate([row(2,380)])['castle'][2]['gain'])
        self.assertEqual(aggregate([]),{})

if __name__=='__main__':unittest.main()
