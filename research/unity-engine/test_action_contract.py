import unittest
from action_contract import Agreement,evidence,omit_one_hold

class LocalProof(unittest.TestCase):
    def test_exact_hold(self):
        commands=[0,6,5,1,4]
        new,n=omit_one_hold(commands,index=1,button=4,allowed=7)
        self.assertEqual((new,n),((0,2,1,1,4),3))
        self.assertEqual(commands,[0,6,5,1,4])
    def test_ambiguous_intervention(self):
        for i,b,a in [(0,4,7),(2,4,7),(1,3,7),(1,4,3),(1,4,5),(5,4,7)]:
            with self.assertRaises(ValueError):omit_one_hold([0,6,5,1,4],index=i,button=b,allowed=a)
    def test_action_is_a_boundary(self):
        q=Agreement(11,10)
        self.assertTrue(q.at_action(10))
        self.assertFalse(q.at_action(11))
        self.assertFalse(q.through(11))
        self.assertTrue(q.through(10))
    def test_counterfactual_post_divergence_is_expected(self):
        before=Agreement(11,10);after=Agreement(20,20)
        x=dict(position=10,horizon=10,originals=[after,after],changed=[before,before],repeat_changed=after,readback=True,safe=True)
        self.assertTrue(evidence(**x)['eligible'])
        for flag in ('readback','safe'):
            self.assertFalse(evidence(**dict(x,**{flag:False}))['eligible'])
        self.assertFalse(evidence(**dict(x,horizon=11))['eligible'])
        self.assertFalse(evidence(**dict(x,changed=[Agreement(10,10),before]))['eligible'])
        self.assertFalse(evidence(**dict(x,repeat_changed=Agreement(20,19)))['eligible'])
        with self.assertRaises(ValueError):evidence(**dict(x,originals=[after]))
        with self.assertRaises(ValueError):Agreement(None,10)
if __name__=='__main__':unittest.main()
