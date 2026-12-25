"""Offline checks. No local, live or immutable user state is accessed."""
from dataclasses import asdict
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
import io

from engine_run import save,read,sha,Guard
from headroom_replay import capacity,quantiles
from transition_experiment import durations
from extend_window import renew
from test_protection import snapshot
from capacity import ceiling

class PressureBudget(unittest.TestCase):
    def test_requirements(self):
        cfg=asdict(Guard())
        for n in range(1,6):
            f=snapshot(available=4352+n*2048,free=6144+n*2048,gpu_free=1536+n*256,system_disk=12288)
            self.assertEqual(ceiling(Guard(),f)['max_safe'],n)
            self.assertTrue(all(v>=0 for v in capacity(f,n,cfg).values()))
            for what in ['available','free','gpu_free','system_disk']:
                denied=dict(f,**{what:f[what]-1})
                self.assertTrue(any(v<0 for v in capacity(denied,n,cfg).values()))
                self.assertLess(ceiling(Guard(),denied)['max_safe'],n)
    def test_percent_reserve(self):
        f=snapshot(limit=80000,available=9228)
        self.assertEqual(capacity(f,1,asdict(Guard()))['commit'],-20)
    def test_gaps_must_not_be_trimmed(self):
        ok=[dict(zip(('from','until','flags'),r))for r in [(0,31,2),(31,50,7),(50,81,3)]]
        self.assertEqual(list(durations(ok,81)),[(0,31,2),(31,50,7),(50,81,3)])
        for rows in [ok[:1],ok[1:],ok+ok,ok[:1]+ok[2:],ok[:1]+[dict(ok[1],flags=8)]+ok[2:]]:
            with self.assertRaises(RuntimeError):list(durations(rows,81))
        self.assertIsNone(quantiles([]))
        self.assertEqual(quantiles([2,1,5])['p95'],5)

class ResumeWindow(unittest.TestCase):
    def fixture(self,root):
        self.work=root/'work';self.work.mkdir()
        p=root/'实验';p.mkdir();f=p/'keys.bin';f.write_bytes(bytes(24))
        cmd=['pending','--mode','full','--tape','@runs/keys.bin']
        save(self.work/'source.json',dict(sealed=True))
        opts=dict(jobs=[cmd],versions={},until=5.,guard='old',roles={'pending':'pace'},
            capture_name='source',capture=sha(self.work/'source.json'),input_sha={'pending':sha(f)})
        save(self.work/'tail.json',opts)
        q=dict(opts,summary_only=True,provenance={'pending':'tail'},tail=sha(self.work/'tail.json'),amendments=[])
        save(self.work/'all.json',q)
        return cmd
    def renew(self,root):
        with patch('extend_window.envroot',return_value=root),patch('extend_window.check_version'),patch('extend_window.time.time',return_value=10):
            with redirect_stdout(io.StringIO()):renew('all','tail','revived','combined',20)
    def test_fresh_rows_only(self):
        with TemporaryDirectory()as tmp:
            base=Path(tmp);cmd=self.fixture(base)
            self.renew(base)
            self.assertEqual(read(self.work/'revived.json')['jobs'],[cmd])
            self.assertEqual(read(self.work/'combined.json')['provenance'],{'pending':'revived'})
            with self.assertRaises(RuntimeError):self.renew(base)
    def test_stale_or_occupied(self):
        for blocker in ['different_tape','present','old_dispatch','stop']:
            with TemporaryDirectory()as tmp:
                base=Path(tmp);self.fixture(base)
                if blocker=='different_tape':(base/'实验/keys.bin').write_bytes(bytes(20))
                if blocker=='present':(base/'实验/pending').mkdir()
                if blocker=='old_dispatch':(self.work/'tail-receipts').mkdir()
                if blocker=='stop':(base/'STOP').touch()
                with self.assertRaises(RuntimeError):self.renew(base)
                self.assertFalse((self.work/'revived.json').exists())
