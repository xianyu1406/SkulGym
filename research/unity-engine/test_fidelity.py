"""No native launches. Exercise resource, clock and statistical boundaries."""
import math,unittest,tempfile,hashlib
import numpy as np
from pathlib import Path
from resources import Guard
from capacity import ceiling,needed_disk
from time_review import discontinuities
from confirm_review import effect
from native_point import view_delta,allowed_point,stage
from engine_run import sha,save

class Cases(unittest.TestCase):
    def sample(self):
        return dict(available=8812,limit=45000,free=14500,gpu_free=9000,storage={'D':30000,'E':8100},system_disk=15000,page_total=14000,cpu=15)
    def test_cohort(self):
        g=Guard();s=self.sample()
        self.assertEqual(ceiling(g,s)['max_safe'],2)
        self.assertEqual(ceiling(g,dict(s,available=8447))['max_safe'],1)
        self.assertEqual(ceiling(g,dict(s,available=8448))['max_safe'],2)
        self.assertEqual(ceiling(g,dict(s,limit=70000))['max_safe'],1)
        self.assertEqual(ceiling(g,dict(s,system_disk=12000))['max_safe'],0)
        self.assertEqual(ceiling(g,dict(s,gpu_free=2020))['max_safe'],1)
        self.assertEqual(ceiling(g,dict(s,cpu=76))['max_safe'],1)
        self.assertEqual(ceiling(g,s,saving=1500,evidence='E')['max_safe'],1)
        with self.assertRaises(ValueError):ceiling(g,s,10)
    def test_forecast(self):
        bound=needed_disk(12000,960,1,1)
        self.assertGreater(needed_disk(12000,960,1,1,True),bound)
        self.assertGreater(needed_disk(12000,1,1,1,False,True),2000)
        self.assertEqual(needed_disk(12000,960,1,3),bound*3)
    def test_physics(self):
        d={'fixed':np.array([0.,1,4,5,5,6]),'fixedNext':np.array([1.,4,5,5,6,7]),
           'speed':np.array([1,1,.2,.2,.2,.2]),'fixedDt':np.array([1,1,.2,.2,.2,.2])/60}
        r=discontinuities(d.__getitem__)
        self.assertEqual((r['none'],r['multiple'],r['extra'],r['affected_near_change'],r['affected_outside']),(1,1,2,1,1))
    def test_randomization(self):
        def record(within,between):
            return {k:{'risk':(within if len(k)==2 else between)}for k in ('aa','bb','a1b1','a2b2','a2b1','a1b2')}
        items=[record(.2,.2)]*8
        baseline=effect(items,'risk')
        self.assertAlmostEqual(baseline['ab_minus_within']['mean'],0.)
        self.assertEqual(baseline['exploratory_exchangeability_p'],1.)
        changed=effect([record(.1,.9)]*12,'risk')
        self.assertLess(changed['exploratory_exchangeability_p'],.001)
        self.assertAlmostEqual(changed['ab_minus_within']['mean'],.8)
    def test_cadence_bounds(self):
        from engine_run import validate_options
        from types import SimpleNamespace
        args=SimpleNamespace(frames=1200,batch=480,repeats=1,slots=1,timeout=30,mode='auto',extra={},tape=None,emit=False)
        validate_options(args)
        args.extra={'LAB_RENDER':'4'}
        with self.assertRaises(ValueError):validate_options(args)
        args.extra={'LAB_NO_CAPTURE':'1'}
        with self.assertRaises(RuntimeError):validate_options(args)
        args.extra.update(LAB_CLOCK='native',LAB_PACE='60')
        validate_options(args)
        args.extra={};args.mode='full'
        with self.assertRaises(RuntimeError):validate_options(args)
    def test_namespace(self):
        self.assertEqual(view_delta({'x':2,'y':None},{'x':2,'z':0}),['y','z'])
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp).resolve();source=root/'run01';slot=source/'slot01';slot.mkdir(parents=True)
            private=stage(slot,None);p=private/'checkpoint.dat';p.write_bytes(b'synthetic')
            save(source/'safety.json',dict(no_clients=True,save_unchanged=True,original_binaries_unchanged=True,faults=[]))
            save(source/'checkpoint.json',dict(family='lab_blank_v1',input='',sha=sha(p)))
            self.assertEqual(allowed_point(root,'run01')[0],p)
            p.write_bytes(b'altered')
            with self.assertRaises(RuntimeError):allowed_point(root,'run01')
            with self.assertRaises(RuntimeError):allowed_point(root,'../run01')
if __name__=='__main__':unittest.main()
