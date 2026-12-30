import unittest
from rolling_recovery import (advance,compare,scope,summarize,METHODS)
from test_airborne_repair import series


def variant(key=1,deck=2,available=True):
    payload=[(key,.1*j,1.) for j in range(1,15)]
    score=dict(used=60,elapsed=1.,tested=1,exhausted=0)
    return dict(summary=score,trajectory=payload if available else [],
               selected=dict(key=key,deck=deck,score=22.,age=14)if available else None)


def samples(n=16):
    return {j:dict(state=dict(x=.1*j,y=1.,target=2,jump=False,dash=True,current=1),
                   alternatives={0:variant(),1:variant(),3:variant(),6:variant()})for j in range(n)}


class Tests(unittest.TestCase):
    def test_first_disagreement(self):
        s=samples(1)
        s[0]["alternatives"][0]=variant(2)
        r=advance(s,0,7,"window","fixed")
        self.assertEqual(r["prefix"],0)
        self.assertEqual(r["change"]["at"],0)
        self.assertEqual(len(r["calls"]),1)
        s=samples(7);s[0]["alternatives"][0]=variant(2)
        a=advance(s,0,7,"window","minimal")
        self.assertEqual(a["prefix"],7)
        self.assertEqual(a["extra_work"],60)
        self.assertTrue(a["calls"][0]["replaced"])

    def test_no_future_credits(self):
        s=samples(1);s[0]["alternatives"][0]=variant(available=False)
        for mode in METHODS:
            r=advance(s,0,5,"window",mode)
            self.assertFalse(r["applicable"])
            self.assertEqual(r["stop"],"no_plan")
        a=samples(7)
        a[6]["alternatives"][0]=variant(2)
        sample=advance(a,0,8,"window","period")
        self.assertEqual(sample["prefix"],6)
        self.assertEqual(sample["change"]["t"],6)

    def test_deviation_before_six(self):
        s=samples(4);s[3]["state"]["y"]=1.3
        s[3]["alternatives"][0]=variant(2,3)
        v=advance(s,0,4,"window","residual")
        self.assertEqual(v["prefix"],3)
        self.assertTrue(v["calls"][-1]["new_deck"])
        self.assertEqual(advance(s,0,4,"window","period")["prefix"],4)

    def test_preexisting_witness(self):
        world=samples(1)[0]
        alts=world["alternatives"]
        alts[1]=variant(available=False)
        q=compare(world["state"],alts)
        self.assertTrue(q["bounds"]["1"]["possible"])
        self.assertFalse(q["bounds"]["1"]["found"])
        self.assertFalse(q["different"])

    def test_current_gate_and_cut(self):
        rows=series()
        areas,ids=scope([dict(t=4)],rows,11)
        self.assertEqual(areas[0]["n"],6)
        self.assertEqual(len(ids),6)
        rows[7]["actor"]=12
        groups,_=scope([dict(t=4)],rows,11)
        self.assertEqual(groups[0]["stop"],"different_actor")
        self.assertEqual(groups[0]["n"],3)

    def test_invalid_request_is_separate(self):
        s=samples(1)
        s[0]["alternatives"][0]=variant(17)
        r=advance(s,0,1,"end","period")
        self.assertFalse(r["change"]["permitted"])
        self.assertEqual(summarize([])["n"],0)


if __name__=="__main__":
    unittest.main()
