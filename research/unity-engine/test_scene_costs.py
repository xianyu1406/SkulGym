from pathlib import Path
import json,unittest
from scene_costs import compare

class SceneCosts(unittest.TestCase):
    def setUp(self):
        self.x=json.loads((Path(__file__).parent/'matched-results/scene-costs26.json').read_bytes())
    def test_conditions(self):
        s=compare(self.x['studies'])
        self.assertEqual(s,self.x['summary'])
        self.assertEqual(s['frames'],32000)
        for x in s['studies'][1:]:
            self.assertFalse(x['reinterpretable_speed'])
            self.assertLess(x['effects']['missing_ratio'],1)
    def test_fail_closed(self):
        for key,v in [('order',-1),('changes',5),('observed',1599),('mode','normal'),('peak',-1),('page',1)]:
            prev=self.x['studies'][1][0][key]
            try:
                self.x['studies'][1][0][key]=v
                with self.subTest(k=key),self.assertRaises(ValueError):compare(self.x['studies'])
            finally:self.x['studies'][1][0][key]=prev
        self.x['studies'][1][0]['waits'][0]['right_censored']=True
        with self.assertRaises(ValueError):compare(self.x['studies'])
