from horizon_scoring import auc,horizon,describe
import unittest

def seed():
    return [dict(frame=i,scene=0,counter=int(i>=3),prediction=[0,.7,1,.3,0,.2][i],
        computed=True,defense_button=(i==2))for i in range(6)]
class Future(unittest.TestCase):
    def test_no_positive(self):
        self.assertIsNone(auc([0,0],[.3,.4]))
        self.assertIsNone(describe([])['brier'])
    def test_rank(self):
        self.assertEqual(auc([0,1,0,1],[.1,.3,.2,.4]),1.)
        self.assertEqual(auc([1,0],[.3,.3]),.5)
        self.assertEqual(auc([1,0],[.2,.3]),0.)
        self.assertEqual(auc([0,1,1,0],[.2,.2,.5,.3]),.625)
    def test_future_only(self):
        q=horizon(seed(),2)
        self.assertEqual(q['overall']['positive'],2)
        self.assertEqual(q['button']['positive'],1)
        self.assertEqual(q['censored_end'],2)
        self.assertEqual(q['overall']['auc'],1.)
    def test_boundary(self):
        x=seed();x[0]['computed']=False
        for i in range(3,6):x[i]['scene']=1
        q=horizon(x,2)
        self.assertEqual(q['scene_change_or_counter_reset'],2)
        self.assertEqual(q['overall']['positive'],0)
        self.assertEqual(q['missing'],1)
        self.assertEqual(q['overall']['n'],1)
        self.assertEqual(q['censored_end'],2)
    def test_missing(self):
        z=seed();z[1]['prediction']=float('nan')
        with self.assertRaises(ValueError):horizon(z,3)
        z[1]['computed']=False
        self.assertEqual(horizon(z,3)['missing'],1)
        z[2]['frame']=4
        with self.assertRaises(ValueError):horizon(z,3)
