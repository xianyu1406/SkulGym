"""No live game, screenshots or controller. All data in this file are synthetic."""
import unittest
from dataclasses import replace
from transfer_core import Action, State, Scenario, Window, moving_box, protect, rank, execute_checked
from paired import compare,holm

class AdapterMock:
    def __init__(self,state):
        self.state=state
        self.calls=[]
        self.answer=None
    def observe(self):return self.state
    def send(self,action,scope,revision,request_id):
        self.calls.append((scope,revision,action,request_id))
    def receipt(self,request_id):return self.answer

class Tests(unittest.TestCase):
    def setUp(self):
        self.s=State("world-3",5,{"currency":10,"parts":8,"unknown":None},
           frozenset({"grow","collect"}),frozenset(),frozenset({"hold","kit","health","uncertain"}))
        self.hold=Action("hold",{}, {},0)
        self.kit=Action("kit",{"currency":6},{"parts":2},1)
        self.hp=Action("health",{"currency":3},{},4)
        self.goal=Action("tier",{"parts":10},{},0,completes=frozenset({"grow"}))
    def rank(self,state,offers,reserve=2,targets=None):
        return rank(state,offers,[Scenario(1,(self.goal,))],reserve={"currency":reserve},
                    per_second=0.2,per_loss=1,goal_bonus=targets or {"grow":9})
    def test_threshold(self):
        self.assertEqual(self.rank(self.s,[self.hold,self.hp,self.kit])[0].key,"kit")
        full=replace(self.s,resources={"currency":10,"parts":10})
        self.assertEqual(self.rank(full,[self.hold,self.hp,self.kit])[0].key,"health")
        self.assertEqual(self.rank(replace(self.s,completed=self.s.goals),[self.hp,self.kit])[0].key,"health")
    def test_reserve(self):
        a=self.rank(self.s,[self.hp,self.kit],5)
        self.assertEqual((a[0].key,a[1].why),("health","reserve"))
        self.assertEqual(self.s.resources["parts"],8)
    def test_missing_currency(self):
        unknown=Action("uncertain",{"unknown":1},{},500)
        a=self.rank(self.s,[unknown,self.hold])
        self.assertEqual(a[1].why,"unknown")
        self.assertIsNone(a[1].score)
    def test_cannot_self_fund(self):
        a=self.rank(self.s,[replace(self.kit,cost={"currency":11},grant={"currency":20})])
        self.assertEqual(a[0].why,"unaffordable")
    def test_impossible(self):
        self.assertEqual(self.rank(self.s,[self.goal])[0].why,"unavailable")
        a=replace(self.kit,requires=frozenset({"absent"}))
        self.assertEqual(self.rank(self.s,[a])[0].why,"prerequisite")
    def test_risk(self):
        self.assertEqual(self.rank(self.s,[replace(self.kit,expected_loss=9),self.hp])[0].key,"health")
    def test_cross_frame(self):
        r=moving_box((-4.,0.),(8.,0.),(.5,.5),1,3)
        self.assertEqual(r,Window(.4375,.5625,3))
        self.assertIsNone(moving_box((-4.,1.),(8.,0.),(.5,.5),1,3))
        self.assertEqual(moving_box((0.,0.),(0.,0.),(1.,1.),2,3),Window(0,2,3))
    def test_multiple(self):
        self.assertEqual(protect([Window(4,5,4),Window(7,8,5)],range(6),span=4,startup=1,opportunity=2),(3,7))
        self.assertEqual(protect([Window(2,9,11)],[0,2,5],span=6,startup=1,opportunity=0),(None,0))
    def test_clock(self):
        a=AdapterMock(self.s)
        self.assertEqual(execute_checked(a,"kit",self.s,"q")[0],"unconfirmed")
        self.assertEqual(len(a.calls),1)
        a.state=replace(self.s,revision=8)
        self.assertEqual(execute_checked(a,"kit",self.s,"q")[0],"stale")
        self.assertEqual(len(a.calls),1)
        a.answer=replace(self.s,revision=9)
        self.assertEqual(execute_checked(a,"kit",a.state,"new")[0],"observed")
    def test_pairing(self):
        data=[dict(case=str(i),scenario="a"+str(i),verified="1",arm=k,
             status="victory"if k=="B"else "death",play_seconds="55") for i in range(6) for k in ("A","B")]
        value=compare(data,"A","B")
        self.assertEqual(value["exact_p"],.03125)
        self.assertIsNone(value["interval"])
        for bad in (data[:-1],data+[data[1]],[dict(data[0],scenario="other")]+data[1:],
                    [dict(data[0],status="error")]+data[1:]):
            with self.assertRaises(ValueError):compare(bad,"A","B")
        self.assertEqual(holm(dict(a=.01,b=.04,c=.05)),dict(a=.03,b=.08,c=.08))
if __name__=="__main__":unittest.main()
