import unittest
from damage_origin import decode,reconcile,prior,health,summarize

class Receipts(unittest.TestCase):
    def test_source(self):
        a=decode("x|-11|pose|shot|basic|5.00|False")
        self.assertEqual((a["attacker"],a["projectile"],a["value"]),(-11,"shot",5))
        self.assertEqual(reconcile([a],5)[0],"unique")
        self.assertEqual(reconcile([a],5.006)[0],"different_amount")
        self.assertEqual(reconcile([a,a],10)[0],"ambiguous")
    def test_flags(self):
        yes=decode("unit||||basic|4.00|True")
        none=decode("unit||||basic|0.00|False")
        self.assertEqual(reconcile([none,yes],4),("unique",yes))
        self.assertEqual(reconcile([none],1)[0],"nonpositive")
        self.assertIsNone(yes["attacker"])
    def test_missing(self):
        self.assertEqual(reconcile(None,5)[0],"missing_state")
        self.assertEqual(reconcile([],5)[0],"missing_call")
        self.assertEqual(reconcile([decode("raw")],5)[0],"format")
        self.assertFalse(decode("x|-8|||a|nan|False")["readable"])
    def test_causality(self):
        states=[dict(choice=7,actor=7,room=int(i>=3),fought=1)for i in range(9)]
        x=prior(7,1,5,{2:{7},4:{7},5:{7}},states,{5:{7}})
        self.assertEqual(x,dict(ranked=[1],chosen=[1,2],fighting=[1,2],captured=[]))
    def test_net(self):
        s=dict(hp=50,shield=5)
        self.assertEqual(health(s,dict(hp=55,shield=0))["category"],"shield")
        self.assertEqual(health(s,dict(hp=30,shield=0))["category"],"both")
        self.assertFalse(health(s,dict(hp=0))["known"])
        self.assertEqual(summarize([])["n"],0)
if __name__=="__main__":unittest.main()
