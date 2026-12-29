import unittest
from jump_witness import SIGNALS
from locked_guides import candidate, follow, match_kind, statistics


def frame(t, lock=False, key=0, held=0):
    flags = ["ground","valid","seen"] + ["block"]*lock
    return dict(t=t, key=key, held=held, room=1, player=12, form="unknown", epoch=3, sampled=262143, floor=2,
                version=7, x=0, taken=0, ground_jump=0, air_jump=0, drop=0, unclassified=0, body_live=True,
                active=1, stage="waiting", phase=0, guard=False, fight=False, actor=0, roof=False, locked=False, deck=1,
                meta=sum(1 << SIGNALS.index(k) for k in flags))


def data(length=20):
    edge=dict(tick=0, kind="drop", op=2, source=2, target=0, goal=0, actor=0)
    controls=[frame(k, k<6, 24 if k==0 else 0, 24 if k==1 else 0) for k in range(length)]
    observations={k:dict(requested=1, to=0, source=2, target=0, movement=2, guided=1, age=k) for k in range(length)}
    return controls,observations,{0},edge


class EdgeTest(unittest.TestCase):
    def test_recovery(self):
        frames, observations, orders, edge=data()
        frames[12]["key"]=24
        frames[13]["held"]=24
        for q in frames[13:]:
            q["drop"]=1
        answer=follow(frames,observations,orders,edge)
        self.assertEqual(answer["times"]["unblocked"],6)
        self.assertEqual(answer["candidate"]["delay"],6)
        self.assertEqual(answer["candidate"]["next_attempt"],6)
        self.assertTrue(answer["candidate"]["natural_by_six"])
        self.assertTrue(answer["candidate"]["continued"])
        self.assertEqual(answer["times"]["desired"],13)

    def test_unknown_and_target_change(self):
        frames,obs,orders,edge=data()
        obs[4]["to"]=1
        self.assertIsNone(follow(frames,obs,orders,edge)["candidate"])
        frames,obs,orders,edge=data()
        del obs[4]
        self.assertFalse(follow(frames,obs,orders,edge)["candidate"]["continued"])
        self.assertIsNone(follow(frames,{},orders,edge)["candidate"])

    def test_no_stale_jump(self):
        for k,v in (("floor",4),("drop",1),("held",1),("version",11),("key",24)):
            frames,obs,orders,edge=data()
            frames[3][k]=v
            self.assertIsNone(follow(frames,obs,orders,edge)["candidate"])

    def test_same_prefix(self):
        a,b,c,d=data(10)
        left=follow(a,b,c,d)
        a[8]["x"]=5
        a[8]["key"]=24
        right=follow(a,b,c,d)
        self.assertEqual(left["candidate"]["delay"],right["candidate"]["delay"])
        self.assertNotEqual(left["candidate"]["next_attempt"],right["candidate"]["next_attempt"])

    def test_cannot_treat_hold_as_edge(self):
        self.assertEqual(match_kind(frame(5, True, 24, 16)), "none")
        self.assertEqual(match_kind(frame(5, True, 24, 0)), "drop")
        self.assertEqual(match_kind(frame(5, True, 16, 0)), "ground_jump")

    def test_eligibility_on_current_support(self):
        frames,obs,orders,edge=data()
        history=dict(issued=False, away=False, switched=False, other=False, new_event=False)
        for k,v in (("deck",0),("active",0),("key",32),("guard",True),("floor",5),("held",16)):
            self.assertIsNone(candidate(dict(frames[9],**{k:v}),obs[9],edge,9,history))
        self.assertIsNotNone(candidate(frames[9],obs[9],edge,9,history))
        self.assertIsNone(candidate(frames[9],obs[9],edge,25,history))


if __name__ == "__main__":
    unittest.main()
