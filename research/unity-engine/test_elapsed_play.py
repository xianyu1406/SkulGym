import unittest
from elapsed_play import align,aggregate,verify
class GameClock(unittest.TestCase):
    def test_controls_do_not_guarantee_game_time(self):
        x=align([dict(tick=0,wall=0,play=10),dict(tick=1800,wall=2,play=26)])
        self.assertEqual(x['control_multiple'],15)
        self.assertEqual(x['net_per_second'],8)
        self.assertTrue(x['two_endpoints'])
    def test_handle_reset_separately(self):
        x=align([dict(tick=0,wall=0,play=12),dict(tick=60,wall=.1,play=15),dict(tick=120,wall=.17,play=0),
                    dict(tick=180,wall=.29,play=1)])
        self.assertIsNone(x['net_per_second'])
        self.assertEqual((x['seen_growth'],x['seen_drop'],x['decreases']),(4,15,1))
    def test_refuse_duplicates_and_elapsed_reversal(self):
        p=[dict(tick=0,wall=0.,play=0),dict(tick=60,wall=.04,play=1)]
        r=dict(case='test',method='sample',receipt='1'*64,points=p,frames=60,start_stop=3.)
        x=dict(schema='engine-clock-comparison/v1',rows=[r])
        x['summary']=aggregate(x);verify(x)
        x['rows'].append(r)
        with self.assertRaises(ValueError):aggregate(x)
        with self.assertRaises(ValueError):align(p+p)
if __name__=='__main__':unittest.main()
