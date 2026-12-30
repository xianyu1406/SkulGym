import unittest
from prospective_action import replay,drift,subset,MODES


def proposal(key=1,deck=4,jump=2,ok=True):
    values=[(key,.1*j,1.) for j in range(1,13)]
    meta=dict(used=60,elapsed=1.,tested=1,exhausted=0)
    return dict(summary=meta,trajectory=values if ok else [],
              selected=dict(key=key,deck=deck,score=22.,age=12,jump=jump,dash=-1)if ok else None)


def series(n):
    return {j:dict(state=dict(x=.1*j,y=1.,target=4,jump=True,dash=True,current=1),
                alternatives={0:proposal(),1:proposal(),3:proposal(),6:proposal()})for j in range(n)}


class TestActions(unittest.TestCase):
    def test_age_not_remaining(self):
        a=dict(t=7,support=2,valid=True,land=33,jump=14,dash=None)
        r=drift(a,0.,dict(t=10,valid=True,support=2,land=36,jump=17,dash=19))
        self.assertEqual(r["jump"],"later")
        self.assertEqual(r["jump_delta"],3)
        self.assertEqual(r["dash"],"new")
        self.assertEqual(r["landing"],3)

    def test_termination(self):
        x=series(1)
        x[0]["alternatives"][0]=proposal(2)
        d=replay(x,0,14,"end","every")
        self.assertEqual(d["common"],0)
        self.assertEqual(len(d["decisions"]),1)
        x[0]["alternatives"][1]=proposal(ok=False)
        self.assertEqual(replay(x,0,5,"end","every_hold")["common"],0)

    def test_revisit_instead_of_retiming(self):
        x=series(5)
        x[0]["alternatives"][0]["trajectory"][2]=(18,.3,1.)
        r=replay(x,0,5,"end","when_needed")
        self.assertEqual(r["common"],5)
        self.assertEqual(r["decisions"][1]["when"],"imminent")
        self.assertEqual(r["temporal"][0]["jump"],"later")

    def test_disappearance(self):
        x=series(5)
        x[2]["alternatives"][0]=proposal(ok=False)
        r=replay(x,0,5,"end","every_hold")
        self.assertEqual(r["common"],2)
        self.assertEqual(r["reason"],"no_plan")
        self.assertEqual(subset([dict(replay={m:r for m in MODES})])["every"]["eligible_then_absent"],1)

    def test_permitted_hold(self):
        x=series(4)
        x[1]["alternatives"][0]=proposal(18)
        result=replay(x,0,4,"end","every_hold")
        self.assertEqual(result["common"],4)
        self.assertEqual(result["decisions"][1]["used"],1)


if __name__=="__main__":
    unittest.main()
