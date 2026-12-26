import unittest
from clock_transfer import score,runs,expand,totals,verify
from pathlib import Path
import contextlib,io

class IrregularPeriods(unittest.TestCase):
    def fixture(self):
        return dict(phase='observed',split='test',digest='unique',period=1.,initial=.6,
           observations=6,rle=runs([(1.,1.,1.,1),(1.,1.,1.,1),(.25,.25,.25,3),(0.,0.,.25,0),(1.,1.,1.,1)]))
    def test_exact(self):
        a=self.fixture();v=score(a)
        self.assertEqual(v['changes'],2)
        self.assertEqual(v['nonunit'],2)
        self.assertEqual(v['native64']['observed']['mismatch'],0)
        self.assertGreater(v['native64']['initial0_errors'],0)
        self.assertEqual(len(expand(a)),5)
        self.assertEqual(len(a['rle']),4)
    def test_coverage(self):
        a=self.fixture()
        with self.assertRaises(ValueError):totals([a,a])
        with self.assertRaises(ValueError):expand(dict(a,observations=5))
        b=dict(a,rle=[list(a['rle'][0])]*2)
        with self.assertRaises(ValueError):expand(b)
        self.assertIn('excluded',score(dict(a,initial=1.1)))
    def test_transferred(self):
        p=Path(__file__).parent/'matched-results/variable-residual26.json'
        if not p.is_file():self.skipTest('measurement block still open')
        with contextlib.redirect_stdout(io.StringIO()):v=verify(p)
        self.assertEqual(v['discovery']['traces'],4)
        self.assertEqual(v['additional']['traces'],32)
        self.assertEqual(v['discovery']['covered'],28796)
        self.assertEqual(v['discovery']['native64_forward_mismatch'],0)
if __name__=='__main__':unittest.main()
