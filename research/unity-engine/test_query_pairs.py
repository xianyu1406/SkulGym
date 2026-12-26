import json,copy,unittest
from pathlib import Path
from query_pairs import compute,verify
class QueryComparison(unittest.TestCase):
    def setUp(self):
        self.q=json.loads((Path(__file__).parent/'matched-results/lookup-pairs27.json').read_bytes())
    def test_actor_coverage(self):
        x=verify(self.q)
        self.assertEqual(sum(t['clients']for t in x['stages'].values()),24)
        self.assertEqual(sum(t['frames']for t in x['stages'].values()),258000)
        self.assertEqual(sum(t['checked']for t in x['stages'].values()),25784)
        self.assertEqual(sum(t['used']for t in x['stages'].values()),19384)
        for t in x['effects'].values():
            self.assertTrue(t['eligible']);self.assertEqual(len(t['pairs']),4)
    def test_require_all_rows(self):
        for n,k,v in [('speed','mode','dual'),('speed','aligned',False),('dual','faults',1),('dual','used',1),
                     ('stages','elapsed',0.),('speed','actions','unexpected')]:
            d=copy.deepcopy(self.q);d['studies'][n]['rows'][0][k]=v
            with self.assertRaises(ValueError,msg=k):compute(d)
        self.q['studies']['speed']['rows'].pop()
        with self.assertRaises(ValueError):compute(self.q)
    def test_reject_pooled_latency_substitution(self):
        self.q['summary']['effects']['hero']['ratio']['p99']=1.
        with self.assertRaises(ValueError):verify(self.q)
if __name__=='__main__':unittest.main()
