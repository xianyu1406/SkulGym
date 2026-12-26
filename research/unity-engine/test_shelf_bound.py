import json, unittest,itertools
from pathlib import Path
from shelf_bound import bound,range_at_bid

class Opportunity(unittest.TestCase):
    def test_limit(self):
        for values in itertools.product((-8,-.5,0,2,4,5,18),repeat=4):
            before=max(0,max(values)-4);after=max(0,max(values))
            self.assertGreaterEqual(after,before)
            self.assertLessEqual(after,before+4)
    def test_classification(self):
        data=dict(evaluated=True,occupied=7,priority=-100,margin=-8)
        self.assertEqual(range_at_bid(data),'still_negative')
        self.assertEqual(range_at_bid(dict(data,margin=-4)),'undetermined')
        self.assertEqual(range_at_bid(dict(data,evaluated=False)),'unpriced')
        self.assertEqual(range_at_bid(dict(data,occupied=9)),'full')
        self.assertEqual(range_at_bid(dict(data,priority=75,margin=90)),'already_capped')
    def test_receipt(self):
        a=dict(room=1,evaluated=True,issued=True,mask=2048,elapsed=1,price=100,gold=400,after=300,
               occupied=8,priority=55,margin=17)
        self.assertEqual(bound([a])['paid'],100)
        for change in ({'elapsed':2},{'after':301},{'mask':0},{'price':0}):
            with self.assertRaises(ValueError):bound([dict(a,**change)])
    def test_export(self):
        for p in (Path(__file__).parent/'matched-results').glob('stock-exposure*.json'):
            q=json.loads(p.read_bytes())
            for k in q['episodes']:self.assertEqual(k['summary'],bound(k['observations']))
