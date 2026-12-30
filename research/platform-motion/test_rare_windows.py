import unittest

from rare_windows import allocate,assess,combine
from test_observed_flight import entry


class ScheduleTest(unittest.TestCase):
    def test_no_lookahead_even_with_late_burst(self):
        original=[entry(t)for t in range(400)]
        amended=original[:351]+[entry(t,stage=4)for t in range(351,400)]
        for n in (0,1,2,4,64):
            with self.subTest(n):
                self.assertEqual(list(allocate(original,n))[:351],list(allocate(amended,n))[:351])
        base=list(allocate(amended,0));held=list(allocate(amended,2))
        self.assertEqual(sum(age>0 for _,age,_ in base),256)
        self.assertEqual(sum(age>0 for _,age,_ in held),256)
        self.assertEqual(base[351][0],"budget")
        self.assertEqual(held[351],("open",1,True))

    def test_takeover_can_happen_inside_an_open_window(self):
        sample=[entry(0),entry(1,stage=4),entry(2,stage=0),entry(3,stage=4)]
        seq=list(allocate(sample,2))
        self.assertEqual(seq[1:], [("continue",n,True)for n in range(2,5)])
        report=assess(sample,{1},{1,3})
        self.assertEqual(report["denominators"]["repeated"],1)
        self.assertEqual(report["methods"]["two"]["results"]["rare_within"],2)
        self.assertEqual(report["methods"]["only"]["results"]["windows"],1)

    def test_budget_counts_all_positions(self):
        sample=[entry(t)for t in range(300)]
        methods=assess(sample,set(),set())["methods"]
        self.assertEqual([methods[k]["results"]["empty"]for k in ("earliest","one","two","four","only")],
                         [0,24,48,96,256])

    def test_boundary_and_duplicate(self):
        sample=[entry(0),entry(1,stage=4,actor=7),entry(2,stage=4,actor=7),None]
        report=assess(sample,{1},{1})
        self.assertEqual(report["methods"]["earliest"]["results"]["first_gap"],1)
        self.assertEqual(report["methods"]["only"]["results"]["first_captured"],1)
        self.assertEqual(report["methods"]["earliest"]["results"]["rare_captured"],1)

    def test_window_limit_can_bind_first(self):
        sample=[entry(t)if t%2==0 else None for t in range(201)]
        self.assertEqual(sum(x[0]=="open"for x in allocate(sample,2)),62)
        self.assertEqual(sum(x[0]=="open"for x in allocate(sample,0)),64)

    def test_missing_observations_stay_unknown(self):
        outcome=combine([dict(data=None,visible={"raw4":7}),dict(data=assess([entry(0)],set(),set()))])
        self.assertEqual((outcome["total"],outcome["measured"],outcome["unknown"]),(2,1,{"raw4":7}))
        self.assertNotIn("rare_eligible",outcome["eligible"])


if __name__=="__main__":
    unittest.main()
