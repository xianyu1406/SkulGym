import csv
import hashlib
import tempfile
import unittest
from pathlib import Path
from support_transfers import derive
from terrain_split import fingerprint,link,compare

class LayoutTests(unittest.TestCase):
    def test_reflect_and_translate(self):
        a=[(-1,4,2,0),(6,9,5,1),(10,11,-3,4)]
        b=[(33-r,33-l,y-9,k) for l,r,y,k in reversed(a)]
        self.assertEqual(fingerprint(a),fingerprint(b))
        self.assertEqual(link(a[0],a[1],1),link(b[2],b[1],1))
        self.assertNotEqual(link(a[0],a[1],1),link(b[1],b[2],1))
        self.assertNotEqual(fingerprint(a),fingerprint(a[:-1]))
    def test_special_support_and_hazard_are_not_new_geometry(self):
        a=[(0,4,0,1)]
        self.assertEqual(fingerprint(a),fingerprint([(0,4,0,7)]))
        self.assertNotEqual(fingerprint(a),fingerprint([(0,4,0,0)]))
    def test_overlap(self):
        row=dict(layout="same",coarse="same",link="rise",form="a",end="hit")
        y=compare(["a"],dict(a=[row],b=[row,dict(row,link="fall"),dict(missing=True)]),["b"])
        self.assertEqual(y["runs"]["b"]["missing"],1)
        self.assertEqual(y["runs"]["b"]["layout"]["n"],0)
        self.assertEqual(y["runs"]["b"]["link"]["n"],1)

class IndependentContacts(unittest.TestCase):
    def data(self,d,change):
        a=dict(tick=10,room=1,version=1,head="any",requested=1,actorReady=1,inputLock=0,ground=1,
               x=0,y=3,vy=-1,ceiling=0,mask=0,held=0,sampled=262143,movement=4,source=0,target=1,
               to=1,goalX=3,goalY=9,action="ride",age=0)
        a["from"]=0
        b=dict(a,tick=11,ground=0,y=3.5,vy=19)
        b["from"]=-1;b.update(change)
        c=dict(a,tick=12,y=9,x=3,age=1);c["from"]=1
        for name,rows in [("steering.tsv",[a,b,c]),("graph.tsv",[dict(kind="ground",flags=2,room=1,version=1,id=0)])]:
            with (d/name).open("w",encoding="utf8",newline="") as g:
                w=csv.DictWriter(g,fieldnames=list(rows[0]),delimiter="\t")
                w.writeheader();w.writerows(rows)
        files={k:hashlib.sha256((d/k).read_bytes()).hexdigest()for k in ("steering.tsv","graph.tsv")}
        return derive(d,dict(tag="synthetic",files=files,contacts=[],layouts={"1.1":"example"}))
    def test_midair_resubmission_keeps_contact(self):
        with tempfile.TemporaryDirectory()as temp:
            r=self.data(Path(temp),{})
            self.assertEqual(r['metrics']['landed'],1)
            self.assertEqual(r['metrics']['reset_in_air'],1)
            self.assertEqual(r['measured'][0]['age'],2)
    def test_discontinuity_is_not_a_landing(self):
        with tempfile.TemporaryDirectory()as temp:
            for edit in ({"version":2},{"held":16},{"sampled":0},{"actorReady":0}):
                r=self.data(Path(temp),edit)
                self.assertEqual(r['metrics']['landed'],0)
                self.assertEqual(r['metrics']['resolved'],0)
if __name__=="__main__":unittest.main()
