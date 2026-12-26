import unittest
import copy
import contextlib
import io
import json
from pathlib import Path
from wide_budget import numbers,Guard,allowance
from higher_group import larger
from native_capacity_export import reconstruct,verify

class HostEnvelope(unittest.TestCase):
    def test_forecast(self):
        v=numbers(763.73,623.59,161.41,14,44)
        self.assertEqual(v['ready_ceiling'],640)
        self.assertEqual(v['tail'],320)
        self.assertGreaterEqual(v['tail'],1.5*v['tail_high']+64)
        self.assertEqual(v['guard']['instance'],960)
        self.assertEqual(v['guard']['ceiling'],896)
        self.assertGreaterEqual(v['guard']['ceiling']-763.73,128)
        self.assertGreaterEqual(v['guard']['instance']+v['extra'],v['original']['instance']+512)
        for k in ('sys_disk','data_disk','gpu','commit','ram','device_start','increased_page','growth_mib_min'):
            self.assertEqual(v['guard'][k],v['original'][k])
    def test_reject_insufficient(self):
        for args in [(701,623,155,10,44),(750,630,158,15,39),(775,719,702,16,62),(680,720,50,12,40)]:
            with self.assertRaises(RuntimeError):numbers(*args)
    def test_projection_independent(self):
        v=numbers(763.73,623.59,161.41,14,44);g=Guard(**v['guard'])
        row=dict(free=16900,available=12672,limit=40806,storage={'D':8500,'E':8100},
            page_total=8900,system_disk=18000,cpu=10,gpu_free=5100)
        for n in range(8):
            bases=[600]*n
            def causes(loss):return allowance(g,dict(row,available=row['available']-sum(bases)-loss),bases,8,v['extra'],175,'E')['causes']
            self.assertFalse(causes(0));self.assertTrue(causes(1))
    def test_slots(self):
        p=dict(depth=1,placement='os',threads=1,case='hero',slots=1)
        self.assertEqual(larger(p,8)['slots'],8)
        self.assertEqual(p['slots'],1)
        for k in (0,9,False):
            with self.assertRaises(RuntimeError):larger(p,k)
        for key,other in (('depth',2),('placement','pair'),('case','castle'),('slots',3)):
            with self.assertRaises(RuntimeError):larger(dict(p,**{key:other}),7)

class WorkVolume(unittest.TestCase):
    def sample(self):
        e=dict(slot=1,entry=0.,exit=3.,n=60,actions='fixed',steps=51,callback=60,digest='unique-one',
           no_ai=True,cpu=4.,terminal='budget')
        return dict(trial='a',width=2,lanes=[e,dict(e,entry=.5,exit=2.5,slot=2,digest='unique-two')],
            active=3.,inclusive=12.,dispatch=12.5,ready=5.,overlap=2/3,p95=1200,p99=1600,private=705,
            sum_private=1405,commit=5200,free=8400,disk=14500,gpu=5600,page_growth=0,warnings=0,aligned=True,
            load=dict(inputs=60,fixed=51,actions='fixed'))
    def test_joint_cost(self):
        r=reconstruct([self.sample()])['2']
        self.assertEqual(r['cold_hz'],10.)
        self.assertEqual(r['active_hz'],40.)
        self.assertEqual(r['per_active_client'],24.)
    def test_withhold(self):
        a=self.sample()
        with self.assertRaises(ValueError):reconstruct([a,a])
        for k,v in (('overlap',.9),('active',3.4),('aligned',False),('warnings',1),('commit',4050)):
            with self.assertRaises(ValueError):reconstruct([dict(a,**{k:v})])
        for k,v in (('n',40),('digest','unique-one'),('terminal','death'),('no_ai',False),('steps',50),('actions','other')):
            x=copy.deepcopy(a);x['lanes'][1][k]=v
            with self.assertRaises(ValueError):reconstruct([x])
    def test_public(self):
        for path in (Path(__file__).parent/'matched-results').glob('native-width*.json'):
            with contextlib.redirect_stdout(io.StringIO()):verify(path)

if __name__=='__main__':unittest.main()
