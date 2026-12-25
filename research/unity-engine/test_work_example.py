from work_example import evaluate,ratio_interval
from pathlib import Path
from unittest import TestCase
import json

class SmallCohort(TestCase):
    def source(self):
        return json.loads((Path(__file__).parent/'data/work-sample.json').read_bytes())
    def test_measurement(self):
        rows=evaluate(self.source())
        z=rows['map_stock']['observed']['ratios']
        self.assertAlmostEqual(z['combat'][0],2.0827119541788437)
        self.assertAlmostEqual(z['input'][0]*z['share'][0],z['combat'][0])
        self.assertIsNone(rows['map_stock']['shared']['ratios']['combat'])
        self.assertEqual(rows['map_stock']['shared']['zero_blocks'],6)
        self.assertLess(rows['map_stock']['bounds'][1],-2.98)
        a,b,c=rows['required_map']['observed']['ratios']['combat']
        self.assertLess(a,1.)
        self.assertLess(b,1.)
        self.assertGreater(c,1.)
    def test_changed_input_budget(self):
        raw=self.source()
        raw['groups']['map_stock']['cases'][0]['shared']['candidate'][0][0]+=1
        with self.assertRaises(ValueError):evaluate(raw)
    def test_replication_and_permutation(self):
        self.assertEqual(ratio_interval([1.]),(1.,1.,1.))
        self.assertEqual(ratio_interval([2.,.1,4.]),ratio_interval([2.,4.,.1]))
        for x in ([],[2.,0.],[1.]*7):
            with self.assertRaises(ValueError):ratio_interval(x)
