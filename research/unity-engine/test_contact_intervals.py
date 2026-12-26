import unittest
from contact_intervals import Clock,measure,series
def episodes(*traces):
    return [dict(events=[[t,k,0,0,c]for t,k,c in seq],limit=limit)for seq,limit in traces]
class Timing(unittest.TestCase):
    def test_stream_no_calendar(self):
        timer=Clock()
        self.assertEqual(timer.observe(3),{})
        self.assertEqual(timer.observe(18),{'last':33})
        self.assertEqual(timer.observe(34),{'last':50,'stable_last':50,'stable_mean':50})
        self.assertEqual(timer.observe(49)['stable_mean'],65)
        self.assertEqual(timer.observe(160),{})
        self.assertEqual(timer.observe(170),{'last':180})
        with self.assertRaises(ValueError):timer.observe(170)
    def test_first_successor_only(self):
        rows=episodes(([(1,1,0),(8,1,1),(15,1,4),(16,1,0),(22,1,7)],40))
        q=measure(rows)
        self.assertEqual(q['methods']['stable_mean']['2']['hit'],0)
        self.assertEqual(q['methods']['last']['2']['positive'],1)
    def test_censoring_and_separate_sources(self):
        rows=episodes(([(0,2,0),(12,2,4),(24,2,0),(36,1,7)],36), ([(1,2,8)],60))
        s=measure(rows)['methods']['stable_mean']
        self.assertEqual((s['2']['censored'],s['2']['hit']),(1,0))
        self.assertEqual((s['0']['censored'],s['0']['assessed']),(0,1))
    def test_cost_and_exposure_differ(self):
        rows=episodes(([(t,1,c)for t,c in zip([0,10,20,30,40],[1,1,1,0,4])],50))
        m=measure(rows)['methods']['stable_mean']['2']
        self.assertEqual((m['hit'],m['positive'],m['amount']),(2,1,4))
if __name__=='__main__':unittest.main()
