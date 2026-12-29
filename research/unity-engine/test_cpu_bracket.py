import unittest
from cpu_bracket import active_at,sample_interval,activity,MARKS,aggregate,contrast


class CPUTime(unittest.TestCase):
    def test_bracket_and_padding(self):
        v=[dict(at=t,cpu=t+4,phase="active") for t in (0,1,2,3)]
        r=sample_interval(v,1.25,4,2.5)
        self.assertEqual((r["low"],r["high"],r["estimate"]),(1,2,1.25))
        self.assertEqual((r["wider_low"],r["wider_high"]),(0,2.5))
        for t in (-.1,4):
            with self.assertRaises(ValueError):
                sample_interval(v,t,4,2.5)

    def test_no_cross_pid_and_reversal(self):
        def sample(t,value):
            return dict(at=t,cpu=10,processes={"1":dict(cpu=value,pid=9,phase="active")})
        rows=[sample(t,t)for t in range(4)]
        spans={"1":(9,0,3)}
        self.assertEqual(len(activity(rows,1,9,spans)),4)
        with self.assertRaises(ValueError):
            activity(rows,1,11,spans)
        with self.assertRaises(ValueError):
            activity(rows+[sample(4,1)],1,9,spans)

    def test_phase_switch_keeps_active_clients(self):
        group={"1":dict(phase="scene/3/720",pid=7),"2":dict(phase="active",pid=8)}
        spans={"1":(7,10,13),"2":(8,11,15)}
        self.assertEqual(active_at(group,12,spans),2)
        self.assertEqual(active_at(group,14,spans),1)
        self.assertEqual(active_at(group,9,spans),0)
        with self.assertRaises(ValueError):
            active_at(group,12,{"1":(2,10,14),"2":(8,11,15)})

    def test_time_gap(self):
        case=[dict(at=t,phase="active",cpu=t)for t in (0,3)]
        with self.assertRaises(ValueError):
            sample_interval(case,1,0,10)

    def test_same_slot_aggregation(self):
        def cases(rate):
            return dict(ends={str(k):dict(n=k,elapsed=k/rate,player=k/rate,sync=0,machine_mean=30,
               all_active=2,samples=2,active_mean=4,
               cpu=dict(seconds=.2,low=k/rate-.1,high=k/rate+.1,estimate=k/rate,
                         wider_low=k/rate-.2,wider_high=k/rate+.2)) for k in MARKS})
        a=aggregate([cases(1000)]*2)
        b=aggregate([cases(800)]*2)
        self.assertAlmostEqual(contrast(a,b)["2880"]["wall_ratio"],1.25)
        self.assertAlmostEqual(contrast(a,b)["2880"]["budget_ratio"],1.25)
        self.assertGreater(contrast(a,b)["2880"]["wider"],0)
        self.assertAlmostEqual(contrast(a,b)["90000"]["cpu_ratio"],1)


if __name__=="__main__":
    unittest.main()
