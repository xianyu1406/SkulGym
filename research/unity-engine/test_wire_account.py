from wire_account import partition,summarize
import unittest

class Elapsed(unittest.TestCase):
    def sample(self):
        return dict(n=100,fixed=100,callbacks=100,batch=10,calls=10,strict=True,proposal_off=True,frequency=1000,
                    window_ticks=700,gap_ticks=360,span_ticks=1060,elapsed=1.10,scene='one',tape='x')
    def test_account(self):
        row=self.sample();a=partition(row)
        self.assertAlmostEqual(a['native'],100/.7)
        self.assertAlmostEqual(a['rate'],100/1.10)
        self.assertAlmostEqual(a['other_us'],400.)
    def test_equal_internal_speed(self):
        base=self.sample();q=dict(base,gap_ticks=10,span_ticks=710,elapsed=.75)
        vs=[dict(base,wire='text'),dict(q,wire='bin'),dict(q,wire='bin'),dict(base,wire='text')]
        a=summarize(vs)[0]
        self.assertEqual(a['update_ratio'],1.0)
        self.assertAlmostEqual(a['rate_ratio'],1.1/.75)
        self.assertAlmostEqual(a['change_us']['between_us'],-3500.)
    def test_deny(self):
        for k,z in [('strict',False),('fixed',99),('elapsed',1.),('calls',11),('gap_ticks',359)]:
            with self.assertRaises(ValueError):partition(dict(self.sample(),**{k:z}))

if __name__=='__main__':unittest.main()
