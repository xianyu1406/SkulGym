"""Stream-level protocol checks without engine or third-party dependencies."""
from dataclasses import replace
from pathlib import Path
from unittest import TestCase
from tempfile import TemporaryDirectory
from trace_exchange import Tape,inspect,compare,write,Mismatch,Tick
import gzip
class Row:
    identity=('trial','version1','seed1','slot1','4-bit')
    start={'area':1}
    terminal='budget'
    def __init__(self,state,periods=(1,1,1),start=40):
        self.rows=[Tick(j,start+j,start+j,4,4,15,15,state,v,.020)for j,v in enumerate(periods)]
    def __iter__(self):
        return iter(self.rows)
class Exchange(TestCase):
    def test_roundtrip(self):
        with TemporaryDirectory()as d:
            p=Path(d).resolve()
            a,b=p/'base.jsonl.gz',p/'same.jsonl.gz'
            n,stamp=write(Row({'hp':3}),a)
            write(Row({'hp':3},start=450),b)
            self.assertEqual(n,3);self.assertEqual(inspect(a)['inputs'],3)
            self.assertTrue(compare(a,b,['hp','@fixed','@seconds'])['matched_declared_projection'])
            self.assertFalse(compare(a,b,['unknown'])['matched_declared_projection'])
            with self.assertRaises(FileExistsError):write(Row({'hp':1}),a)
    def test_types_and_missing(self):
        with TemporaryDirectory()as d:
            p=Path(d).resolve();a=p/'a.jsonl.gz';b=p/'b.jsonl.gz'
            write(Row({'alive':False,'other':None}),a)
            write(Row({'alive':0,'other':None},periods=(0,2,1)),b)
            q=compare(a,b,['alive','@fixed','other'])
            self.assertEqual(q['changed'],{'alive':3,'@fixed':2,'other':0})
            self.assertEqual(q['missing'],{'other':0})
            self.assertFalse(q['matched_declared_projection'])
    def test_incomplete(self):
        with TemporaryDirectory()as d:
            p=Path(d).resolve();a=p/'ok.jsonl.gz';b=p/'truncated.jsonl.gz'
            write(Row({'x':0}),a)
            with gzip.open(a,'rb')as f:q=f.readlines()
            with gzip.open(b,'wb')as f:f.writelines(q[:-1])
            with self.assertRaises(Mismatch):inspect(b)
            with gzip.open(b,'wb')as f:f.writelines(line.replace(b'"x":0',b'"x":1')for line in q)
            with self.assertRaises(Mismatch):inspect(b)
            with self.assertRaises(Mismatch):write(Row({'@fixed':1}),p/'bad.jsonl.gz')
    def test_cross_input_boundary(self):
        with TemporaryDirectory()as d:
            p=Path(d).resolve();a=p/'a.jsonl.gz';b=p/'b.jsonl.gz'
            r=Row({'world':2});write(r,a)
            r.rows[1]=replace(r.rows[1],requested=2,applied=2)
            write(r,b)
            with self.assertRaises(Mismatch):compare(a,b,['world'])
