from tick_contract import Tick,contrast,Mismatch
from dataclasses import replace
from unittest import TestCase
class Tape:
    identity=('fixture','3','fixed')
    terminal='budget'
    start={'zone':2}
    def __init__(self,*items):self.rows=items
    def __iter__(self):return iter(self.rows)
class Contract(TestCase):
    def one(self,hp=7):
        return Tick(0,100,100,4,4,15,15,dict(hp=hp),0,0.)
    def test_distinct_clocks(self):
        t=self.one();y=replace(t,engine=42,input_at=42)
        q=contrast(Tape(t),Tape(y),('hp',))
        self.assertTrue(q['matched_declared_projection'])
        self.assertEqual(q['physics'],[0,0])
        self.assertFalse(contrast(Tape(t),Tape(y),('hp','rng'))['matched_declared_projection'])
    def test_nonunit_physics(self):
        a=self.one()
        b=replace(a,index=1,engine=101,input_at=101,physics=3,seconds=1/60)
        q=contrast(Tape(a,b),Tape(a),('hp',))
        self.assertEqual(q['unshared'],1);self.assertFalse(q['matched_declared_projection'])
        self.assertEqual(q['physics'],[3,0])
    def test_delivery(self):
        a=self.one()
        for b in (replace(a,observed=4),replace(a,applied=0),replace(a,input_at=99),replace(a,index=1),replace(a,seconds=float('nan')),
                     replace(a,requested=8,applied=8)):
            with self.assertRaises(Mismatch):contrast(Tape(a),Tape(b),('hp',))
        q=contrast(Tape(a),Tape(self.one(6)),('hp',))
        self.assertEqual(q['first_difference'],{'hp':0})
