from cache_contrast import measure
from pathlib import Path
import unittest,json

def sample(case='tree'):
    return json.loads((Path(__file__).parent/'matched-results'/f'paired_{case}_678_26.json').read_bytes())

class PlacementComparisons(unittest.TestCase):
    def test_cases(self):
        for case,count in [('hero',1008000),('tree',504000)]:
            result=measure(sample(case))
            self.assertEqual(result['clients'],84)
            self.assertEqual(result['frames'],count)
            self.assertTrue(all(k['eligible']for k in result['rows'].values()))
    def test_arm(self):
        x=sample()
        for z in x['local']['batches']:z['load']['placement']='os'
        with self.assertRaises(ValueError):measure(x)
    def test_mismatch(self):
        x=sample()
        x['baseline']['batches'][0]['order']=x['local']['batches'][0]['order']
        with self.assertRaises(ValueError):measure(x)
        x=sample()
        x['paired']['7']['cold']['ratio']=10.
        with self.assertRaises(ValueError):measure(x)
    def test_mixed(self):
        x=sample()
        x['local']=sample('hero')['local']
        with self.assertRaises(ValueError):measure(x)
