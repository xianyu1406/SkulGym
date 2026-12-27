import copy
import csv
import tempfile
import unittest
from pathlib import Path
from dash_report import audit,build,write

def fixture():
    rows=[]
    for c in ('hero','tree'):
        for d in (-1,1):
            for h in range(4):
                for b in (True,False):
                    pos=[0.]*4+[float(d*i) if b else 0. for i in range(1,13)]
                    action=[0]*4+[int(b)]*12
                    clock=dict(face=[1]*16,root=pos,foot=pos,usable=[1]*16,running=action,evading=action,invulnerable=[0]*16)
                    signed={name:[d*pos[3+k]for k in (3,6,12)]for name in ('root','foot')}
                    rows.append(dict(scene=c,d=d,h=h,dash=b,state=clock,t=30,signed=signed))
    samples=[dict(split=i,run=j,columns=['tick','prior','dx','enemies','other','hurt'],excluded=dict(any=1),
            events=[[3,'same',.25,True,False,False],[6,'reverse',-.25,True,False,False],
               [9,'none',2,True,True,False],[12,'none',-1,False,False,False]])
            for i in (0,1) for j in range(1,7)]
    return dict(schema=1,basis={str(k):'fixture'for k in range(4)},samples=samples,cases=rows)

class Panel(unittest.TestCase):
    def test_summary(self):
        raw=fixture();s=audit(raw)['0']
        self.assertEqual((s['events'],s['visible'],s['kept']),(30,18,12))
        self.assertEqual(s['reverse']['opposite'],6)
        self.assertEqual(s['same']['aligned'],6)
        edited=copy.deepcopy(raw)
        edited['cases'][3]['state']['face'][2]=-1
        with self.assertRaises(ValueError):audit(edited)
        raw['cases'][0]['state']['root'][9]=99
        with self.assertRaises(ValueError):audit(raw)
    def test_portable(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d);write(p/'a.json',fixture())
            build(p/'a.json',p/'b')
            self.assertNotIn('__LOCAL_DATA__',(p/'b/dashboard.html').read_text('utf8'))
            with (p/'b/motion.csv').open('r',encoding='utf8')as f:
                self.assertEqual(len(list(csv.reader(f))),513)
