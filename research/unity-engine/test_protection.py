"""Safety tests without starting a live application."""
from unittest import TestCase
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from capacity import ceiling
from envelope import limit,description,controlled_sample
from resources import Guard
from early_warning import EarlyWarning

def snapshot(**overrides):
    return {**dict(available=7600,limit=42500,system_disk=20480,free=12800,gpu_free=8000,cpu=8,storage={'D':31000,'E':81000},page_total=11000),**overrides}

class Safeguards(TestCase):
    def test_burst_before_hard_threshold(self):
        meter=EarlyWarning();g=Guard()
        self.assertFalse(meter.sample(0.,snapshot(),g))
        self.assertIn('commit_burst',meter.sample(1.,snapshot(available=g.commit+880),g))
        self.assertFalse(meter.sample(8.,snapshot(available=g.commit+725),g))
        self.assertIn('ram_burst',meter.sample(8.3,snapshot(free=6700),g))
        self.assertIn('storage_burst',meter.sample(9.,snapshot(system_disk=g.sys_disk+1800),g))
    def test_steady_cpu(self):
        w=EarlyWarning();g=Guard()
        self.assertFalse(w.sample(4.,snapshot(cpu=97),g))
        self.assertFalse(w.sample(15.,snapshot(cpu=98),g))
        self.assertIn('sustained_high_system_cpu',w.sample(16.,snapshot(cpu=99),g))
        self.assertFalse(w.sample(17.,snapshot(cpu=14),g))
    def test_tighter_limits(self):
        ordinary=Guard()
        small=limit(756.)
        for field in ('ram','sys_disk','gpu','commit','data_disk'):
            self.assertGreaterEqual(getattr(small,field),getattr(ordinary,field))
        self.assertLess(small.ceiling,ordinary.ceiling)
        self.assertGreater(small.instance,756.*1.5+256)
        self.assertEqual(ceiling(ordinary,snapshot())['max_safe'],1)
        self.assertEqual(ceiling(small,snapshot())['max_safe'],2)
        self.assertEqual(ceiling(small,snapshot(available=7400))['max_safe'],1)
        self.assertEqual(ceiling(small,snapshot(system_disk=14335))['max_safe'],0)
        self.assertIn('private',small.reasons(snapshot(),[small.ceiling+1]))
        with self.assertRaises(ValueError):limit(1800.)
    def test_evidence_only(self):
        with TemporaryDirectory()as folder:
            p=Path(folder)/'sample.bin';p.write_bytes(b'\0'*24000)
            kwargs=dict(mode='full',frames=6000,slots=2,repeats=3,batch=960,threads=1,emit=False,tape=p,build='probe',case='source',
                    extra=dict(LAB_WARM='1',LAB_CALLBACKS='1',LAB_RANDOM='1'))
            self.assertEqual(description(SimpleNamespace(**kwargs))['batch'],960)
            for k,v in [('mode','auto'),('frames',7201),('slots',3),('repeats',7),('threads',2),('extra',{})]:
                with self.assertRaises(ValueError):description(SimpleNamespace(**{**kwargs,k:v}))
    def test_rising_load_denied(self):
        s=dict(ceiling=2,readings=[{'facts':snapshot()}for _ in range(10)])
        controlled_sample(s)
        for key,value in [('available',7000),('cpu',72),('page_total',11500)]:
            with self.assertRaises(ValueError):controlled_sample({**s,'readings':s['readings']+[{'facts':snapshot(**{key:value})}]})
