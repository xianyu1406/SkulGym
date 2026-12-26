from stream_review import compare,total
from unittest import TestCase

class FreshSamples(TestCase):
    def sample(self,n):
        return dict(arm=n,frames=200,raw_samples=80,eligible=40,updates=1,active=2.,total_seconds=5.,verification=.05,
          actor_interval=1.8,drain=.2,extracts=.1,optimizer=.05,python_cpu=.3,learner_cpu=.1,terminal='budget',max_unconsumed_samples=45,
          actions='origin',samples='experience',scratch_hash='temporary')
    def test_time_basis(self):
        v=total([self.sample(0),self.sample(0)])
        self.assertEqual(v['active_hz'],20)
        self.assertEqual(v['inclusive_hz'],8)
        self.assertEqual(v['usable_per_input'],.2)
        self.assertEqual(v['counts']['active'],4)
    def test_order_and_payload_agreement(self):
        q=[self.sample(k)for k in (0,1,1,0)]
        x=compare(q,1,0)
        self.assertTrue(x['identity']['samples']['all_equal'])
        q[0]['scratch_hash']='mismatch'
        with self.assertRaises(RuntimeError):compare(q,1,0)
        with self.assertRaises(RuntimeError):compare(q[:3],1,0)
