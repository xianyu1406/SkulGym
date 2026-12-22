"""Portable boundary checks without a game, driver, GPU runtime or user profile."""
import json,struct,unittest,tempfile
from pathlib import Path
import numpy as np
import state_wire as sw
from prefix_gate import IDMap, check_pair
from resources import Guard
from engine_run import replay_mask
from fidelity import seed_bootstrap
def synthetic():
    raw={}
    for j,(k,t)in enumerate(sw.fields):
        a={'Int32':j-100,'Single':.25,'Int64':2**39+j,'String':'检查'+str(j),'Boolean':bool(j%2)}
        v=a[t.rstrip('[]')]
        raw[k]=[v,v]if t.endswith('[]')else v
    return raw
def encode(raw):
    def item(t,x):
        if t=='String':
            buf=x.encode()
            return struct.pack('<I',len(buf))+buf
        return struct.pack('<'+sw.primitive[t],x)
    out=bytearray(sw.header.pack(0x57495231,sw.token,len(sw.fields)))
    for k,t in sw.fields:
        x=raw[k]
        if t.endswith('[]'):
            out+=struct.pack('<I',len(x))+b''.join(item(t[:-2],v)for v in x)
        else:out+=item(t,x)
    return bytes(out)
class EngineTests(unittest.TestCase):
    def test_memory_admission(self):
        g=Guard()
        s=dict(free=13000,available=10240,limit=48000,system_disk=19600,storage={'D':19200},page_total=16000,gpu_free=6300,cpu=25)
        self.assertEqual(g.reasons(s,[900],True,16000),[])
        self.assertIn('commit',g.reasons(dict(s,available=6800),[900],True,16000))
        for k,v,r in [('system_disk',3000,'system_disk'),('storage',{'x':420},'storage'),('free',2000,'physical'),('gpu_free',50,'vram'),('cpu',95,'cpu_busy'),('page_total',17200,'pagefile_grew')]:
            self.assertIn(r,g.reasons(dict(s,**{k:v}),[],True,16000))
        self.assertTrue(g.emergency(dict(s,available=2900),[510]))
        self.assertFalse(g.emergency(s,[1400]))
    def test_roundtrip(self):
        v=synthetic();q=sw.decode(encode(v));self.assertEqual(q,v)
        self.assertEqual(sw.verify(q,v),(368,[]))
    def test_bad_schema_and_extent(self):
        data=encode(synthetic())
        for raw in [data[:1],data[:2701],data[:-1],data+b'0',b'\0\0'+data[2:],data[:5]+b'xxx'+data[8:]]:
            with self.assertRaises(ValueError):sw.decode(raw)
    def test_empty(self):
        v=synthetic()
        for k,t in sw.fields:
            if t.endswith('[]'):v[k]=[]
            elif t=='String':v[k]=''
        self.assertEqual(sw.decode(encode(v)),v)
    def test_numeric_change(self):
        v=synthetic();b=sw.decode(encode(v));b['hp']+=.125
        self.assertIn('hp',sw.verify(v,b)[1])
        b.pop('hp')
        with self.assertRaises(ValueError):sw.verify(v,b)
    def test_tape_rejects_invalid_buttons(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/'presses'
            p.write_bytes(struct.pack('<iii',0,32,64))
            self.assertEqual(replay_mask(p,3),[0,32,64])
            with self.assertRaises(RuntimeError):replay_mask(p,4)
            for v in (3,12,-1,1<<18):
                p.write_bytes(struct.pack('<i',v))
                with self.assertRaises(RuntimeError):replay_mask(p,1)
    def test_temporal_bijection(self):
        m=IDMap()
        self.assertTrue(m.observe(-31,-92))
        self.assertTrue(m.observe(-31,-92))
        self.assertFalse(m.observe(-31,-91))
        self.assertFalse(m.observe(-5,-92))
        self.assertFalse(m.observe(0,-9))
        self.assertTrue(m.linked(-31,-92))
        self.assertFalse(m.linked(100,101))
    def test_field_gate(self):
        a=synthetic();a['sweeps']=[];a['hits']=[]
        for f in ('enemyIds','projectileIds','objectIds','wardIds','mechanismIds','breakableIds'):a[f]=[]
        for f in ('playerId','moveId','barrierId','interacting'):a[f]=0
        a['enemyIds']=[-800];a['hits']=['Source|-800|||Basic|2|False']
        b=dict(a,enemyIds=[-801],hits=['Source|-801|||Basic|2|False'])
        self.assertFalse(check_pair(a,b,IDMap(),42,42)[1])
        c=dict(b,enemyBoxes=[.1,.5])
        self.assertIn('enemyBoxes',check_pair(a,c,IDMap(),42,42)[1])
        c=dict(b,hits=['Source|-801|||Basic|4|False'])
        self.assertIn('hits',check_pair(a,c,IDMap(),42,42)[1])
    def test_paired_stats(self):
        self.assertEqual(seed_bootstrap([1.,2.,3.])['mean'],2.0)
        self.assertIsNone(seed_bootstrap([])['interval'])
        self.assertIsNone(seed_bootstrap([1.])['interval'])
        self.assertEqual(seed_bootstrap([2.,2.])['interval'],[2.,2.])
if __name__=='__main__':unittest.main()
