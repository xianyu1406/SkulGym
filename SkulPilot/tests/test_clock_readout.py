from pathlib import Path
import unittest,sys
sys.path.insert(0,str(Path(__file__).absolute().parents[1]))
from pilot.clock_readout import Readout,describe

class GameTiming(unittest.TestCase):
    def read(self,values):
        f=Readout()
        for i,k in enumerate(values):
            f.sample(dict(frame=360*i,playSeconds=k),77.+i/2)
        return f.result()
    def test_different_clocks(self):
        u=self.read([19,19,21,24,27])
        self.assertEqual((u['active_seconds'],u['last'],u['controls'],u['controls_per_second']),(2.,27,1440,720))
        self.assertEqual((u['nominal_x'],u['game_x']),(12.,4.))
        self.assertIn('4.00 倍',describe(u))
    def test_inactive_period(self):
        v=self.read([200,200,200])
        self.assertEqual(v['game_x'],0.)
        self.assertGreater(v['controls_per_second'],0.)
    def test_hidden_resets_are_not_interpolated(self):
        v=self.read([1,3,0,4,6])
        self.assertIsNone(v['game_seconds']);self.assertIsNone(v['game_x'])
        self.assertEqual((v['observed_increase'],v['observed_drop'],v['decreases']),(8,3,1))
        for k in (-2,None,4.5,True):
            x=self.read([3,k,4]);self.assertIsNone(x['game_x'])
            self.assertEqual(x['missing'],1)
    def test_disorder_label_survives(self):
        v=Readout()
        v.sample({'frame':0,'playSeconds':0},0)
        a=v.result()
        self.assertIsNone(a['controls_per_second'])
        v.sample({'frame':200,'playSeconds':2},0)
        self.assertEqual(v.result()['nonmonotone_host'],1)
        self.assertIsNone(v.result()['game_x'])
if __name__=='__main__':unittest.main()
