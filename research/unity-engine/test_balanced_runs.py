import copy, unittest, json
from pathlib import Path
from balanced_runs import summarize, rebuild

def example():
    rows=[]
    for j,block in enumerate(((0,1,2),(2,1,0),(1,2,0),(0,2,1),(2,0,1),(1,0,2))):
        for arm in block:
            rows.append(dict(arm=arm,case=('a','b')[j%2],id=len(rows),agreement=True,
                hz=(10,20,5)[arm]*(j+1),inclusive=4,cpu=1,peak=2,group=2,mono=1,p95=3,p99=4,
                frames=60,callbacks=60,mean=1))
    return rows

class TestBlocks(unittest.TestCase):
    def test_shared_time_trend(self):
        a,b=summarize(example())['effects']['hz']
        self.assertAlmostEqual(a['mean_ratio'],2)
        self.assertAlmostEqual(b['mean_ratio'],.5)
        self.assertEqual(a['above'],6)
        self.assertAlmostEqual(a['omit_one_range'][0],2)
        self.assertEqual(b['within']['a']['below'],3)
    def test_invalid(self):
        for key,value in [('id',1),('arm',1),('case','b'),('agreement',False),('callbacks',2),
                          ('cpu',float('nan')),('peak',-1),('mean',0),('inclusive',20),('p95',8)]:
            rows=example()
            rows[0][key]=value
            with self.subTest(field=key),self.assertRaises(ValueError):
                summarize(rows)
    def test_order(self):
        rows=example()
        rows[0],rows[1]=rows[1],rows[0]
        with self.assertRaises(ValueError):summarize(rows)
    def test_bundled(self):
        for f in (Path(__file__).parent/'matched-results').glob('balanced-*.json'):
            q=json.loads(f.read_bytes())
            self.assertEqual(rebuild(q),q['result'])
