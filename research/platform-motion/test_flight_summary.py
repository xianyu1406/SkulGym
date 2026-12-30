import unittest
from flight_summary import history,origin,combine_windows
from observed_flight import MODES


def form(ends="different"):
    steps=[
        dict(when=10,actual=2,chosen=dict(age=12,deck=3,key=2,jump=3,dash=-1),
             cost=64,kept=False,tried=False,suffix=None),
        dict(when=11,actual=2,chosen=dict(age=12,deck=3,key=1 if ends=="different"else 2,jump=3,dash=-1),
             cost=20,kept=False,tried=True,suffix=None,offered=16),
    ]
    q={i:dict(current=2,held=2,source=1,target=3,goal=4)for i in [10,11]}
    real={10:dict(stop="contact",age=19,floor=3,damage=7,ceiling=0,reversals=2)}
    methods={k:dict(stop=ends,common=1 if ends=="different"else 2,log=steps)for k in MODES}
    return dict(t=10,methods=methods,bounds=dict(stage=3)),q,real


class ActualComparison(unittest.TestCase):
    def test_unavailable_is_not_failure(self):
        e,q,r=form()
        self.assertEqual(origin(q[10],r[10]),"edge")
        self.assertEqual(origin(q[10],dict(r[10],stop="end")),"unknown")
        self.assertEqual(origin(q[10],dict(r[10],floor=1)),"back")
        self.assertEqual(origin(q[10],dict(r[10],floor=4)),"goal")

    def test_conflicts_use_original_labels(self):
        records=[history(*form()),history(*form("gap"))]
        v=combine_windows(records)
        self.assertEqual(v["outcomes"],dict(edge=2))
        self.assertEqual(v["methods"]["reuse"]["disagree"],dict(edge=1))
        self.assertEqual(v["methods"]["feedback"]["sums"]["delayed_jump"],2)

    def test_causal_stop(self):
        raw,q,d=form()
        raw["methods"]["free"]["log"][0]["chosen"]["key"]=1
        with self.assertRaisesRegex(ValueError,"command history"):history(raw,q,d)

    def test_no_differences(self):
        row=history(*form("other_input"))
        self.assertIsNone(row["methods"]["feedback"]["change"])
        self.assertEqual(row["shared"],2)


if __name__=="__main__":
    unittest.main()
