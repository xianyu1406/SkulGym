import unittest

from tracking_identity import confirmed,identity_filter,pair,decision
from test_suffix_review import make,prior,state,checked


def label(t):
    return dict(tick=t,room=2,head="controlled",version=1,source=3,target=5,to=7,battleActor=23,
                fought=1,requested=1,actorReady=1,inputLock=0,sampled=262143,mask=2,held=2,goalX=13.+t)


class TrackingIdentityTest(unittest.TestCase):
    def test_against_actor_substitution(self):
        self.assertTrue(confirmed(label(1),label(2)))
        self.assertFalse(confirmed(None,label(1)))
        for k,v in dict(tick=3,room=3,head="changed",version=2,battleActor=21,source=4,target=6,to=8,held=1,
                        sampled=0,actorReady=0,inputLock=1,fought=0,requested=0).items():
            with self.subTest(k):self.assertFalse(confirmed(label(1),dict(label(2),**{k:v})))
        self.assertFalse(confirmed(dict(label(1),battleActor=0),dict(label(2),battleActor=0)))

    def test_unauthorized_motion_or_aim_change(self):
        p=prior()[0]
        self.assertTrue(identity_filter(p,dict(state(),tracked=False,target=5.)))
        self.assertTrue(identity_filter(p,dict(state(),tracked=True,aim=5.)))
        self.assertFalse(identity_filter(p,dict(state(),tracked=True,target=5.)))

    def test_new_estimate_can_defeat_old_cost(self):
        p=prior()[0];now=dict(state(),tracked=True,target=3.5)
        x=checked();x.update(kept=False,suffix=make(cost=9))
        new=decision("feedback",p,now,x)
        self.assertEqual(new["offered"],8)
        self.assertFalse(new["kept"])
        x.update(kept=True,chosen=x["suffix"])
        with self.assertRaisesRegex(ValueError,"current price"):decision("feedback",p,now,x)

    def test_refresh_does_not_authorize_key_change_on_tape(self):
        p=prior()[0];now=dict(state(),tracked=True,target=3.5)
        x=checked();x.update(suffix=make(key=1),chosen=make(key=1))
        with self.assertRaisesRegex(ValueError,"same keys"):decision("tape",p,now,x)

    def test_original_rejection_not_imputed_after_disagreement(self):
        old=dict(reasons=["objective"],cost=32,chosen=make())
        new=dict(reasons=[],tracked=True,suffix=make(),kept=True,cost=1,chosen=make(key=1))
        a=dict(stop="end",common=2,log=[old,old]);b=dict(stop="different",common=0,log=[dict(new,when=12)])
        match=pair(a,b,"reuse")
        self.assertEqual(match["totals"]["paired"],1)
        self.assertEqual(match["totals"]["not_observed"],1)
        self.assertEqual(match["totals"]["accepted"],1)


if __name__=="__main__":
    unittest.main()
