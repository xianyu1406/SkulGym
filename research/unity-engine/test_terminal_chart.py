import copy,json,re,unittest
from terminal_chart import render
from terminal_ledger import assess
class TestPage(unittest.TestCase):
    def setUp(self):
        x=dict(label='probe_1',arm='audit',checkpoint_input='same',controls=9,king_tick=3,
           turn=6,health=3,meter=dict(active_seconds=2,game_seconds=1),cost=dict(elapsed=3,cpu=2,peak=5),
           basis='hidden</script>',reference='first',device=None,mode=None,wait=dict(periods=[],advance=0,finish=0),
           ui=dict(count=1,parts=[dict(start=0,end=1,first=7,last=7,keys={'0':1},dt=0,travel=0,stage='result_panel')],
                   last_observation_missing=True,matched=0,mismatch=0,unknown=0),
           game=dict(terminal=True,alive=True,king_event=True,committed=False,exported=False,
            reopened=False,same_file=False,king_retained=False,continued=None,wins_before=2,wins_after=None,goal_met=None))
        x['classification']=assess(x)
        self.v=dict(schema='native-terminal-chain/v1',rows=[x])
    def test_static(self):
        page=render(self.v,'a'*64)
        self.assertNotIn('@@',page);self.assertNotIn('hidden</script>',page)
        text=re.search(r'<script id="source-data" type="application/json">(.+?)</script>',page).group(1)
        self.assertEqual(json.loads(text)['rows'][0]['basis'],'hidden</script>')
        self.assertNotIn('<script src',page)
    def test_unrelated(self):
        duplicate=copy.deepcopy(self.v['rows'][0]);self.v['rows'].append(duplicate)
        with self.assertRaises(ValueError):render(self.v,'a'*64)
        duplicate.update(label='other',checkpoint_input='different')
        with self.assertRaises(ValueError):render(self.v,'a'*64)
    def test_invalid_claim(self):
        self.v['rows'][0]['classification']['king_handoff']=True
        with self.assertRaises(ValueError):render(self.v,'a'*64)
if __name__=='__main__':unittest.main()
