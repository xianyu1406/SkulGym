from rolling_actor import setup,ready,window,prior_labels,dispatch
import threading
import unittest

class Bounded(unittest.TestCase):
    def test_intake(self):
        rows=[dict(facts=dict(available=4000),bounds=dict(causes=[]))for _ in range(8)]
        yes=window(rows)
        self.assertFalse(ready([yes]));self.assertTrue(ready([yes,yes]))
        rows[-1]['facts']['available']-=385
        self.assertFalse(ready([yes,window(rows)]))
        self.assertFalse(ready([yes,window(rows[:7])]))
        with self.assertRaises(Exception):prior_labels('mirror_free',['one'])
    def test_rounds(self):
        for mode in ('mixed_wave','mixed_free','mirror_wave','mirror_free'):
            lanes,jobs=setup(mode);w=lanes['width']
            q=dict(width=w,work=jobs,condition=mode)
            mapping={};order=[]
            def take(i,k):
                mapping[i]=k
                if i<=w:self.assertEqual(i,k)
            def play(job,barrier):
                if barrier:barrier.wait(timeout=2)
                order.append(job['ticket'])
                return dict(slot=job['ticket'])
            ready=dispatch(q,take,play,self.fail)
            self.assertEqual([r['slot']for r in ready],list(range(1,w*2+1)))
            self.assertEqual(sorted(mapping),sorted(order))
            if mode.endswith('_wave'):
                self.assertEqual(sorted(order[:w]),list(range(1,w+1)))
                self.assertTrue(all(mapping[n+w]==n for n in range(1,w+1)))
    def test_abort(self):
        layout,jobs=setup('mixed_wave')
        q=dict(width=2,work=jobs,condition='mixed_wave')
        stop=threading.Event()
        def play(job,barrier):
            if job['ticket']==1:raise RuntimeError('fixture')
            barrier.wait(timeout=2)
        with self.assertRaises(Exception):dispatch(q,lambda *a:None,play,stop.set)
        self.assertTrue(stop.is_set())
