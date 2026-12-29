import struct
import unittest
import tempfile
from pathlib import Path
from movement_inputs import STEP, FULL, parse, disjoint, summarize, evidence

def fixture():
    start=dict(x=0.,y=0.,width=.2,height=1.,room=1,version=2,head="a",ground=True,deck=1,roof=False,wall=False,dashing=False,usable=True)
    positions={k:dict(start)for k in range(25)}
    states=[dict(mask=0,room=1,version=2,valid=True,held=0,taken=0 if k<5 else 10,shield=0,sampled=FULL)for k in range(25)]
    p=dict(x=0.,y=0.,deck=1,danger=0,contact=0,fixed=0)
    forecast=[dict(movement=0,calibrated=dict(p),default=dict(p,x=1.),actual_overlap=0)for i in range(22)]
    record=dict(t=0,prior=0,body=dict(start,floor=1),form="a",geometry=dict(room=1,version=2),risks=[{}])
    return record,states,positions,forecast


class ConditionalCommands(unittest.TestCase):
    def test_overlap_and_injury(self):
        r=fixture()
        r[3][4]["actual_overlap"]=2
        r[3][7]["actual_overlap"]=3
        a=evidence(*r)
        self.assertEqual((a["label"],a["inbound"]),(5,5))
        s=summarize([a]);self.assertEqual(s["risk"]["injury"],1)
        self.assertEqual(s["risk"]["indicators"]["actual"]["within_two"],0)
        self.assertEqual(s["risk"]["indicators"]["spatial"]["within_two"],1)
        self.assertEqual(s["horizons"]["22"]["all"]["default"]["distance"]["mean"],1.)
    def test_interruption(self):
        for key,value,reason in [("version",3,"geometry"),("head","b","changed"),("usable",False,"inactive")]:
            a=fixture()
            a[2][3][key]=value
            if key=="version":a[1][3][key]=value
            d=evidence(*a)
            self.assertEqual((d["age"],d["visible"],d["coverage"]),(22,2,reason))
            self.assertEqual(summarize([d])["sensitivity"]["missing"]["injured"],1)
            self.assertIsNone(d["label"])
    def test_missing_readback(self):
        a=fixture();a[1][4]["held"]=1
        r=evidence(*a);self.assertEqual((r["age"],r["visible"],r["coverage"]),(3,3,"readback"))
        self.assertEqual(summarize([r])["observable"],0)
    def test_sampling_order(self):
        x=list(disjoint([dict(t=j)for j in [1,2,6,22,23,30,44,45]]))
        self.assertEqual([r["t"]for r in x],[1,23,45])
    def test_edges(self):
        a=fixture()
        a[1][0]["mask"]=16;a[1][1].update(held=16,mask=16);a[1][2]["held"]=16
        a[3][0]["movement"]=16
        self.assertEqual(evidence(*a)["age"],22)
        a[3][1]["movement"]=16
        with self.assertRaises(ValueError):evidence(*a)
    def test_wire(self):
        with tempfile.TemporaryDirectory()as d:
            f=Path(d)/"forecast.bin"
            wire=struct.pack("<8s5i",b"SGFUTR01",2,22,0,1,0)+STEP.pack(0,1.,0.,1,0,0,0,2.,0.,1,0,0,0,255)+struct.pack("<3i",-1,1,0)
            f.write_bytes(wire);q,=parse(f,2)
            self.assertEqual(q[2][0]["actual_overlap"],255)
            f.write_bytes(wire+b"!")
            with self.assertRaises(ValueError):list(parse(f,2))
if __name__=="__main__":unittest.main()
