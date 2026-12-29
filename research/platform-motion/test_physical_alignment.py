import unittest
from physical_alignment import direct,follow,summarize
from post_input import PIPE,MISSING
from joint_binary import motion,HORIZON


def case():
    phases={k:str(MISSING)for k in PIPE}
    phases.update(navCount="0",fights="1",core="2",fight="2",resolve="1",issued="1")
    path=0
    actions=[motion(path,i) for i in range(HORIZON)]+[1]
    outcomes=[dict(room="1",version="2",mask=str(m),held=str(actions[i-1]),sampled="262143",
                 dealt=str(i+10),taken="0")for i,m in enumerate(actions)]
    states={i:dict(r,head="b",inputLock="0",actorReady="1",ground="0",requested="1",to="2",
                   ceiling=str(int(2<=i<=3))) for i,r in enumerate(outcomes)}
    phases["issued"]=str(actions[0])
    options=dict(keys=[actions[0]]*4,observed=actions[0],applied=actions[0],
            acts=[dict(selected=dict(path=0))for _ in range(4)])
    return options,outcomes,phases,states,dict(baseId="10",proposedId="11",actualId="10")


class TestPhysical(unittest.TestCase):
    def test_readback_limits(self):
        args=case()
        r=follow(0,*args)
        self.assertEqual(r["contact"],[2])
        self.assertEqual(r["agreement"],[HORIZON]*4)
        self.assertEqual(r["actual_damage"],HORIZON)
        args[1][6]["sampled"]="0"
        r=follow(0,*args)
        self.assertEqual(r["span"],5)
        self.assertEqual(r["reason"],"command")

    def test_switch_and_interruption(self):
        args=case()
        args[3][4]["head"]="new"
        self.assertEqual(follow(0,*args)["span"],3)
        args[3].pop(2)
        self.assertEqual(follow(0,*args)["span"],1)
        sample=follow(0,*args)
        sample.update(keys=[sample["observed"],2,1,18],any_actor=False)
        self.assertEqual(summarize([sample])["all"]["same_final"],1)
        self.assertEqual(summarize([])["all"]["n"],0)

    def test_stage_tape(self):
        p=case()[2]
        r=direct(dict(p,issued="1"))
        self.assertEqual(r["changed"],["resolve"])
        with self.assertRaises(ValueError):
            direct(dict(p,core="-1"))
        args=case()
        args[2]["issued"]="98304"
        with self.assertRaises(ValueError):
            follow(0,*args)


if __name__=="__main__":
    unittest.main()
