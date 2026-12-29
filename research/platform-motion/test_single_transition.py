import unittest
from single_transition import choices, eligibility, validate_assignment, application, ACTION, END
from test_plan_layers import state as frame


def tape(base, issued, take, terminal=0, extra=False):
    rows=ACTION.pack(0,base,issued,terminal)+ACTION.pack(1,0,24 if extra else 0,0)
    return b"SGONE001"+rows+END.pack(-1,2,1,take,take)


class OneRelease(unittest.TestCase):
    def test_controller_mask(self):
        x=[frame(0,key=24),frame(1,0,held=24)]
        base,edits,_,done=choices(tape(0,24,1),x)
        self.assertEqual(edits,[0])
        self.assertEqual(done,1)
        self.assertEqual(base[0],(0,0))
        for trigger in (tape(32,24,1),tape(64,24,1),tape(0,24,0),tape(0,24,1,terminal=1),
                        tape(1,24,1,extra=True),tape(0,24,1)[:-2]):
            with self.assertRaises(ValueError):
                choices(trigger,x)

    def test_offer_controls(self):
        x=dict(tick=0,current=1,why="review",planned=24,op=2)
        g=dict(now=1,closed=0,before=0)
        control=[(1,0)]
        u=dict(tick=0,flag=1,reference=0,base=1,issued=24,prior=0)
        self.assertEqual(validate_assignment([g],[x],[u],control,[0]),[0])
        for edit in (dict(why="visible_risk"),dict(planned=8),dict(op=1)):
            self.assertFalse(eligibility(0,dict(x,**edit),g,control,[]))
        with self.assertRaises(ValueError):
            validate_assignment([g],[x],[u],control,[])

    def test_physical_commit(self):
        a=frame(0,key=24)
        b=frame(1,0,held=24,floor=-1,drop=1)
        c=frame(2,0,floor=1,drop=1)
        for f in (a,b,c):
            f.update(body_live=True,dmg=0,actor=0,fight=False)
        x=dict(reference=0,base=0,issued=24,kind="next",tick=1,prior=24,events=1,drops=1,
               air=1,adopted=1,flag=1,reason="adopted")
        choice=dict(t=-2,closed=0,source=0,target=1,goal=1,actor=0)
        r=application([a,b,c],{},[choice],[(0,0)],[0],1,[x])
        self.assertEqual(r["arrived"],2)
        self.assertEqual(r["goal_at"],2)
        self.assertTrue(r["adopted"])
        with self.assertRaises(ValueError):
            application([a,dict(b,drop=0),c],{},[choice],[(0,0)],[0],1,[x])

    def test_no_trigger(self):
        self.assertIsNone(application([],{},[],[],[],0,[]))
        self.assertEqual(validate_assignment([],[],[],[],[]),[])


if __name__=="__main__":
    unittest.main()
