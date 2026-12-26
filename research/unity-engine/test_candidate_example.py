import unittest
import json
from pathlib import Path
from candidate_example import evaluate,example

class StageResults(unittest.TestCase):
    def test_six_origins(self):
        x=example()
        self.assertEqual(sum(r['controls']for r in x['totals'].values()),1076108)
        self.assertEqual(x['totals']['candidate']['combat'],187538)
        self.assertIsNone(x['paired']['candidate_stock']['p99_ms'])
        self.assertAlmostEqual(x['paired']['candidate_stock']['opportunities'][0],2.00318,places=5)
        self.assertTrue(x['paired']['candidate_stock']['rate'][1]<1<x['paired']['candidate_stock']['rate'][2])
        self.assertLess(x['paired']['candidate_reference']['max_planner_ms'][2],.13)
    def test_coverage(self):
        source=Path(__file__).parent/'data/candidate-work.json'
        for index,value in [(0,-1),(3,.01),(1,50000),(6,3.)]:
            x=json.loads(source.read_bytes());x['blocks'][0]['stock'][0][index]=value
            with self.assertRaises(ValueError):evaluate(x)
    def test_missing_replication(self):
        x=json.loads((Path(__file__).parent/'data/candidate-work.json').read_bytes())
        x['blocks'][0]['stock'].pop()
        with self.assertRaises(ValueError):evaluate(x)
if __name__=='__main__':unittest.main()
