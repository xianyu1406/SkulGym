from residual_followup import score
from pathlib import Path
import json, unittest

class Paired(unittest.TestCase):
    def setUp(self):
        self.q=json.loads((Path(__file__).parent/'matched-results/phase-outcome26.json').read_bytes())
    def test_terminal(self):
        r=score(self.q)
        self.assertEqual(r,self.q['result'])
        self.assertEqual(1,r['pairs']['center']['equal_completed'])
        self.assertEqual(1,r['pairs']['center']['equal_died'])
        self.assertEqual(16,r['hits'])
    def test_shift(self):
        x=next(q for q in self.q['samples']if q['arm']=='center')
        x['phase']=.4
        self.assertEqual(score(self.q)['hits'],15)
    def test_repeat(self):
        self.q['comparisons'][0]=self.q['comparisons'][1]
        with self.assertRaises(ValueError):score(self.q)
    def test_no_cloned_trajectory(self):
        self.q['samples'][1]['trace']=self.q['samples'][0]['trace']
        with self.assertRaises(ValueError):score(self.q)
    def test_death_is_not_completion(self):
        x=next(r for r in self.q['samples']if r['terminal']=='death'and r['frames']<r['budget'])
        x['terminal']='budget'
        with self.assertRaises(ValueError):score(self.q)
