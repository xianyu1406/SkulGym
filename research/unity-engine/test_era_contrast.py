from era_contrast import compute,verify
from pathlib import Path
import unittest

def samples():
    rows=[]
    for scene in ('tree','hero'):
        for k,arm in enumerate(((0,1,3,2),(1,2,0,3),(2,3,1,0),(3,0,2,1))):
            for i,c in enumerate(arm):
                t=(10,5,8,2)[c]*(k+1)
                rows.append(dict(signature=str(len(rows)),scene=scene,cell=c,block=len(rows)//4,position=i,mask=scene,
                    frames=100,steps=100,calls=100,complete=True,aligned=True,workers=1 if c%2 else 8,
                    active=t,cold=t+8,preparation=5,reset=3,cpu10k=40,private=750,p95=100,p99=150,mean=98))
    return rows
class Balanced(unittest.TestCase):
    def test_factorial(self):
        q=compute(samples())['scenes']['hero']
        self.assertAlmostEqual(5.,q['contrasts']['combined']['hz']['ratio'])
        self.assertAlmostEqual(2.,q['jobs_by_environment']['hz']['ratio'])
    def test_integrity(self):
        for k,v in [('workers',1),('frames',90),('complete',False),('mask','unknown'),('cell',3),('p99',1),('cpu10k',float('inf'))]:
            rows=samples();rows[0][k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):compute(rows)
    def test_separate(self):
        rows=samples();rows[0]['aligned']=False
        q=compute(rows)['scenes']
        self.assertFalse(q['tree']['comparable'])
        self.assertTrue(q['hero']['comparable'])
    def test_published(self):
        for f in (Path(__file__).parent/'matched-results').glob('engine-era-*.json'):
            verify(f)
