from capacity_choice import choose
from pathlib import Path
import json
import unittest

class Selection(unittest.TestCase):
    def load(self):
        base=Path(__file__).parent/'matched-results';values=[]
        for name,depth in [('native-width-eight26',1),('native-width-stagger26',2)]:
            data=json.loads((base/(name+'.json')).read_bytes())
            values.extend(dict(t,depth=depth,qualified=True)for t in data['stats'].values())
        return values
    def test_measured(self):
        rows=self.load()
        for goal,w,d in [('cold',6,2),('throughput',7,1),('single',1,1)]:
            v=choose(rows,goal,8)
            self.assertEqual([v['choice']['width'],v['choice']['depth']],[w,d])
            self.assertGreaterEqual(v['choice'][v['comparison']],.97*v['best_observed'])
        self.assertEqual(choose(rows,'cold',1)['choice']['width'],1)
    def test_no_claim_without_evidence(self):
        rows=self.load();self.assertIsNone(choose([dict(x,problems=['physical'])for x in rows],'cold',8))
        self.assertIsNone(choose([dict(x,qualified=False)for x in rows],'throughput',8))
        with self.assertRaises(ValueError):choose(rows+rows[:1],'cold',8)
        with self.assertRaises(ValueError):choose([dict(rows[0],active_hz=float('nan'))],'cold',8)
        with self.assertRaises(ValueError):choose([dict(rows[0],batches=1)],'cold',8)
        with self.assertRaises(ValueError):choose(rows,'cold',0)
    def test_pressure_limits(self):
        rows=self.load()
        for n in range(1,9):
            filtered=[dict(x,problems=['near reserve']if x['width']>n else[])for x in rows]
            self.assertEqual(choose(filtered,'cold',8)['choice']['width'],choose(rows,'cold',n)['choice']['width'])
            self.assertLessEqual(choose(filtered,'throughput',8)['choice']['width'],n)
    def test_host_labels(self):
        low,near,best=self.load()[:3]
        base=dict(active_hz=1000,cold_hz=800,cpu10k=5)
        first=dict(low,**base);second=dict(near,active_hz=1030,cold_hz=824,cpu10k=10)
        self.assertEqual(choose([first,second],'cold',8)['choice']['width'],1)
        self.assertEqual(choose([first,second],'cold',8,0.)['choice']['width'],2)

if __name__=='__main__':unittest.main()
