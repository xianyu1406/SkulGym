from fixed_castle import interval_proof
from placement_matrix import treatments
from boot_profiles import variant
from pathlib import Path
import unittest,numpy as np,ast

class Scene:
    def __init__(self):
        self.num=1200;self.latest={};self.fields={}
        self.fields['speed']=np.ones(1200);self.fields['hasMap']=np.ones(1200)
    def __call__(self,k):return self.fields.setdefault(k,np.zeros(1200))

class Measurement(unittest.TestCase):
    def test_idle_is_not_progress(self):
        r=Scene();r('speed')[:100]=0
        a=interval_proof(r)
        self.assertEqual(a['no_change_max'],1200)
        self.assertEqual(a['no_change_600'],1200)
        self.assertEqual(a['paused'],100)
        r('px')[700:]=1
        x=interval_proof(r)
        self.assertEqual(x['moving'],1)
        self.assertEqual(x['no_change_600'],700)
        r('hp')[450:]=56
        self.assertEqual(interval_proof(r)['no_change_600'],0)
    def test_composition(self):
        a=treatments('locality');b=treatments('memory')
        self.assertEqual(len({v for x,v in a}),1)
        self.assertEqual(len({x for x,v in b}),1)
        self.assertEqual(a[0],b[0])
        with self.assertRaises(ValueError):treatments('game logic')
    def test_boot_does_not_change_live_guard(self):
        for k in ('engine_run.py','engine_bench.py','staggered_boot.py','resources.py','intake_alignment.py'):
            f=Path(__file__).parent/k;s=f.read_text(encoding='utf-8-sig');v=variant(k,s)
            ast.parse(v)
            if k in ('engine_bench.py','staggered_boot.py'):
                self.assertNotEqual(s,v)
                self.assertIn('depth in (1,2,3)',v)
            else:self.assertEqual(s,v)
if __name__=='__main__':unittest.main()
