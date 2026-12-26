"""Check lead intervals, unknown observations and resource conflicts using no game data."""
import unittest
from action_windows import opportunity,counts,evaluate

def segment(last=30,amount=4,limit=40):
    events=[[0,2,0,0,0],[10,2,0,0,0],[20,2,0,0,0]]
    if last is not None:events.append([last,2,0,0,amount])
    return [dict(events=events,limit=limit)]
def reader(allow=lambda t:True,act=lambda t:0,disabled=0,invalid=None):
    return lambda t:dict(flags=(4096|2|int(allow(t))|disabled),live=True,key=act(t),complete=t!=invalid,shield=0)
class WindowTest(unittest.TestCase):
    def test_cannot_see_the_next_action_early(self):
        r=opportunity(segment(),reader(lambda t:t==26))
        t=r['ledger'][0];self.assertEqual(t['first'],26)
        self.assertTrue(t['positive']);self.assertEqual(r['counts']['unspent_amount'],4)
        self.assertFalse(opportunity(segment(),reader(lambda t:t==27))['ledger'][0]['available'])
        self.assertFalse(opportunity(segment(),reader(lambda t:t==26,invalid=26))['ledger'][0]['available'])
    def test_persistent_conditions(self):
        for mark in [4,8,64,128,2048]:
            x=opportunity(segment(),reader(disabled=mark));self.assertFalse(x['ledger'][0]['available'])
        for flag in [32,512]:
            x=opportunity(segment(),reader(act=lambda t:flag))
            self.assertEqual(x['counts'].get('unspent_paid',0),0)
        x=opportunity(segment(),reader(act=lambda t:64))
        self.assertEqual(x['counts']['unspent_with_attack'],1)
    def test_unknown_future_and_supersession(self):
        x=opportunity(segment(None,limit=23),reader());self.assertEqual(x['counts']['censored'],1)
        self.assertEqual(x['counts'].get('known',0),0)
        x=opportunity(segment(21),reader());self.assertTrue(x['ledger'][0]['superseded'])
        self.assertEqual(x['counts'].get('available',0),0)
        with self.assertRaises(ValueError):counts([dict(x['ledger'][0],positive=True)])
    def test_preserve_negative_costs(self):
        x=opportunity(segment(29,0),reader())
        self.assertTrue(x['ledger'][0]['hit'])
        self.assertFalse(x['ledger'][0]['positive'])
        self.assertGreater(x['counts']['unspent_no_cost'],0)
        rec=dict(id='one',results=x)
        with self.assertRaises(ValueError):evaluate(dict(schema='timing-action-opportunity/v1',samples=[rec,rec]))
if __name__=='__main__':unittest.main()
