import unittest
from action_outcomes import clock_issue, f32, check_impacts, inspect_switch, inspect_uses, ranked


def fake(k,actor):
    return dict(tick=str(k),actor=str(actor),fought="1",room="1",version="2",mask="1",sampled="262143",
                held="1",valid="1",taken="0",kills="1",at=str(10*k+1),sum="0",total="0",hitCount="0",
                prior="1"if k else "0",choices="0",choice="0",original="0",requested="0",requestTick="-1",allowed="0")


def gate(real,steps=20,prior=0):
    return dict(tick="30",at="300",previous=str(prior),last=str(30-steps),clock=str(real),former="0",
                delta=str(real),logic=str(int(steps<15 or bool(prior&2048))),wall=str(int(f32(real)<f32(.209))),
                fire=str(int(steps>=15 and prior&2048==0 and f32(real)>=f32(.209))))


class TestOutcomes(unittest.TestCase):
    def test_clocks(self):
        self.assertEqual(clock_issue(gate(.209)), "pass")
        self.assertEqual(clock_issue(gate(.2089)), "wall")
        self.assertEqual(clock_issue(gate(.5,14)), "logic")
        self.assertEqual(clock_issue(gate(.5,15)), "pass")
        self.assertEqual(clock_issue(gate(.5,20,2048)), "logic")
        self.assertEqual(clock_issue(gate(.05,2)), "both")
        with self.assertRaises(ValueError):clock_issue(dict(gate(.1),fire="1"))

    def test_wrong_actor(self):
        rows=[fake(0,-2),fake(1,-5)]
        rows[1].update(total="4.5",hitCount="1",sum="4.5")
        event=dict(tick="0",at="5",room="1",seq="1",key="1",victim="-5",amount="4.5",actor="-2",credited="4.5",sum="4.5")
        impacts,score=check_impacts([event],rows)
        self.assertEqual(impacts[0],[(-5,4.5)])
        self.assertEqual(score,4.5)
        for k,v in (("at","13"),("key","0"),("sum","8"),("seq","3"),("actor","4")):
            with self.assertRaises(ValueError):check_impacts([{**event,k:v}],rows)

    def test_credits(self):
        rows=[fake(0,1),fake(1,2),fake(2,2),fake(3,1),fake(4,2)]
        a=inspect_switch(rows,[],{1:[(1,2),(4,9)],3:[(2,1)]},1,None,3)
        self.assertEqual(a["first"],dict(new=3,old=1,other=1))
        self.assertEqual(a["credited"],dict(new=1.,old=2.,other=9.))
        self.assertTrue(a["back_before_hit"])
        self.assertEqual(a["through"],3)
        self.assertFalse(a["no_new"])
        self.assertTrue(inspect_switch(rows,[],{},1,None,3)["no_new"])

    def test_confirmation(self):
        rows=[fake(0,1),fake(1,2),fake(2,2),fake(3,2)]
        rows[3]["held"]="0"
        a=inspect_switch(rows,[],{2:[(2,10)]},1,None,2)
        self.assertEqual((a["through"],a["stop"]),(1,"unconfirmed"))
        self.assertFalse(a["no_new"])
        self.assertIsNone(a["first"]["new"])
        rows[3]["room"]="4"
        self.assertEqual(inspect_switch(rows,[],{},1,None,2)["stop"],"scene")
        self.assertEqual(inspect_switch(rows[:3],[],{},1,None,2)["stop"],"budget")

    def test_preceding_actor_eligibility(self):
        rows=[fake(i,4 if i else -2)for i in range(3)]
        row=rows[1]
        row.update(choice="4",choices="2",original="-2")
        opts=[dict(tick="1",actor="-2",room="1",last="-2",value="2.1"),
              dict(tick="1",actor="4",room="1",last="-2",value="1.1")]
        self.assertTrue(ranked(opts,row))
        ret=inspect_switch(rows,opts,{1:[(4,5)]},1,"both")
        self.assertTrue(ret["both_eligible"])
        self.assertAlmostEqual(ret["advantage"],1.,places=5)
        with self.assertRaises(ValueError):ranked(opts,dict(row,choice="-2"))
        with self.assertRaises(ValueError):ranked(opts[:1],row)

    def test_mixed_requests(self):
        rows=[fake(i,1) for i in range(32)]
        rows[30].update(requested="2",allowed="1",requestTick="30")
        data=inspect_uses(rows,{30:[gate(.1,20,1),gate(.4,20,1)]},100)
        self.assertEqual(data["calls"],{"wall":1,"pass":1})
        self.assertEqual(data["controls"],{"mixed":1})
        self.assertFalse(data["rising"])

    def test_new_focus_is_not_proof_of_purchase(self):
        rows=[fake(i,1)for i in range(3)]
        rows[1].update(mask="2048",focus="2",name="Q",price="0",offer="",mode="",reason="use")
        fields=("bones","gold","items","objects","quartz","hp","shield")
        for row in rows:row.update({k:"0"for k in fields})
        rows[2].update(held="2048",focus="3")
        result=inspect_uses(rows,{},10)
        self.assertTrue(result["rising"][0]["focus_left"])
        self.assertEqual(result["rising"][0]["delta"]["gold"],0)
