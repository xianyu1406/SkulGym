from test_jump_witness import frame
from command_receipts import Receiver,Context
from post_input import opportunity,readiness,diagnose,followup
import unittest


def make():
    rows=[frame(0,18),frame(1,2,18),frame(2,2,2),frame(3,2,2),frame(4,2,2)]
    for r in rows:
        r.update(stage="motion",fight=True,actor=-6,body_live=True,nav=1,taken=0,
                 choices=dict(nav=r["key"],core=r["key"],issued=r["key"]))
    bank=Receiver()
    for j in range(9):
        bank.issue(j,9,16,Context(False,"motion"))
        bank.receive(j+1,9,16,True)
    return rows,bank


class Opportunities(unittest.TestCase):
    def test_release_first(self):
        r,b=make()
        q=opportunity(r,0,"ground_jump",b)
        self.assertEqual((q["opportunity"],q["held_goal"]),(2,2))
        self.assertEqual(q["termination"],"end")
        self.assertIsNone(readiness(r[2],"drop",b))
        self.assertIsNone(readiness(r[2],"air_jump",b))
        self.assertIsNone(readiness(r[2],"ground_jump",Receiver()))

    def test_retarget(self):
        r,b=make()
        r[1]["actor"]=2
        q=opportunity(r,0,"ground_jump",b)
        self.assertIsNone(q["held_goal"])
        self.assertEqual(q["target_changed"],1)
        self.assertEqual(q["opportunity"],2)
        r[1]["actor"]=r[0]["actor"]
        r[1]["floor"]=3
        self.assertIsNone(opportunity(r,0,"ground_jump",b)["held_goal"])

    def test_next_attempt(self):
        r,b=make();r[2]["key"]=18
        q=opportunity(r,0,"ground_jump",b)
        self.assertEqual(q["first_press"],2)
        self.assertEqual(q["termination"],"readback")
        self.assertIsNone(q["held_goal"])
        r,b=make()
        for p in r[2:]:p["ground_jump"]=1
        q=opportunity(r,0,"ground_jump",b)
        self.assertEqual(q["first_event"],2)
        self.assertIsNone(q["held_goal"])

    def test_overlap(self):
        r,b=make()
        q=diagnose(r,[dict(t=0,event="none",expecting="ground_jump",accepted=False)],b)
        self.assertEqual(q["signals"]["nav"],1)
        self.assertEqual(q["signals"]["core"],1)
        self.assertEqual(q["signals"]["issued"],1)
        self.assertEqual(q["categories"]["inactive"],1)
        self.assertEqual(followup(q["cases"])["without_repeat"],1)
        r[0]["key"]=r[0]["choices"]["issued"]=2
        self.assertEqual(diagnose(r,[],b)["categories"]["withdrawn"],1)


if __name__=="__main__":unittest.main()
