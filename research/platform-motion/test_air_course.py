import unittest
from air_course import eligible,evaluate_options,summarize,aligned,BRANCH,FIELDS


def candidate(i=0,deck=2,**patch):
    x=dict(index=i,key=1,deck=deck,queried=1,complete=1,limited=0,roof=0,wall=0,harm=0,warning=0,
           spike=0,spring=0,edge=0,overrun=0,jump=-1,dash=-1,jumped=0,boosted=0,
           valid=1,estimate=12+i,score=20+i)
    return dict(x,**patch)


def state():
    return dict(known=True,target=5,goal=7)


class AirControl(unittest.TestCase):
    def test_unknown_rejects(self):
        self.assertFalse(eligible(candidate(),False))
        for key in ("wall","roof","harm","spike","spring","edge","overrun","warning"):
            self.assertFalse(eligible(candidate(**{key:1}),True))
        self.assertFalse(eligible(candidate(jump=6),True))
        self.assertFalse(eligible(candidate(dash=24),True))
        self.assertFalse(eligible(candidate(key=-1),True))

    def test_support_order_and_cost(self):
        rows=[candidate(i,i+1)for i in range(7)]
        for j in (2,3,5):
            rows[j].update(queried=0,complete=0)
        best,n=evaluate_options(rows,state(),0)
        self.assertEqual(n,7)
        self.assertEqual(best["deck"],1)
        rows[6].update(score=8)
        self.assertEqual(evaluate_options(rows,state(),6)[0]["deck"],7)
        rows[5].update(queried=1)
        with self.assertRaises(ValueError):
            evaluate_options(rows,state(),6)

    def test_only_one_pose_per_support(self):
        pool=[candidate(0),candidate(1,queried=0,complete=0),candidate(2,deck=4)]
        best,n=evaluate_options(pool,state(),0)
        self.assertEqual(n,2)
        self.assertEqual(best["index"],0)
        pool[0].update(complete=0)
        self.assertEqual(evaluate_options(pool,state(),2)[0]["index"],2)

    def test_no_future_movement_credit(self):
        track=dict(trajectory=[(1,0.,1.),(1,1.,2.),(1,2.,2.)],selected=candidate(deck=4))
        actual=dict(length=3,buttons=[1,2,1],x=[0.,8.,9.],y=[1.,9.,-6.],landing=4)
        z=aligned(track,actual)
        self.assertEqual(z["matched"],1)
        self.assertEqual(z["prefix_error"],[0.])
        actual["buttons"][0]=2
        self.assertEqual(aligned(track,actual)["first_difference"],0)

    def test_no_winner(self):
        r=candidate(warning=1,valid=0,queried=0,complete=0)
        self.assertEqual(evaluate_options([r],state(),-1),(None,0))
        with self.assertRaises(ValueError):
            evaluate_options([r],state(),0)
        self.assertEqual(summarize([])["n"],0)
        self.assertEqual(len(FIELDS),len(BRANCH.unpack(bytes(BRANCH.size))))


if __name__=="__main__":
    unittest.main()
