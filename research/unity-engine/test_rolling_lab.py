import unittest
from rolling_lab import active_limits,Guard,dispatch,LANES,WAVES,physical,clear_identity,synchronize,KINDS
from rolling_review import aggregate
from collections import Counter
import concurrent.futures,threading

class EventBarrier:
    def __init__(self):
        self.aborted=False;self.waits=0
    def wait(self,timeout):
        if self.aborted:raise AssertionError('aborted')
        self.waits+=1
    def abort(self):self.aborted=True

class DispatchTests(unittest.TestCase):
    def test_allocation(self):
        self.assertEqual(WAVES,3);self.assertEqual(LANES,2)
        for mode in ('fixed','auto'):
            x=dispatch(mode)
            self.assertEqual(x,tuple(reversed(x)))
            self.assertEqual(Counter(x),{v:2 for v in KINDS})
        self.assertEqual([physical(i) for i in range(1,7)],[1,2,1,2,1,2])
        self.assertFalse(clear_identity([1,3]))
        self.assertTrue(clear_identity([6,1]))
        with self.assertRaises(RuntimeError):physical(7)
    def test_headroom(self):
        base=dict(available=9856,limit=40806,free=11648,page_total=8837,system_disk=20000,storage={'E':10000,'D':15000},gpu_free=7200,cpu=10)
        def measure(peers,**delta):return active_limits({**base,**delta},peers,Guard(),8837,1408,'E',1500)
        self.assertFalse(measure([])['reasons'])
        self.assertIn('reserve swing',measure([],available=9855)['reasons'])
        self.assertEqual(measure([1000])['reserve'],3096)
        self.assertFalse(measure([1000],available=8856,free=10648)['reasons'])
        self.assertIn('reserve swing',measure([1000],available=8855)['reasons'])
        self.assertIn('private',measure([3000])['reasons'])
        self.assertIn('paging',measure([0],page_total=8838)['reasons'])
        self.assertIn('future logs',measure([],storage={'E':8000})['reasons'])
        with self.assertRaises(RuntimeError):measure([500,500])
    def test_barriers(self):
        for mode in KINDS:
            a=EventBarrier();b=EventBarrier();confirmed=[]
            x=synchronize(mode,1,lambda t,barrier:[t,barrier is not None],a,b,confirmed.append,self.fail)
            self.assertEqual(x,[[i,mode=='group']for i in [1,3,5]])
            self.assertEqual(confirmed,[3,5])
            self.assertEqual(b.waits,0 if mode=='independent'else 2)
    def test_interrupted(self):
        def reject(k):raise ValueError('hold')
        calls=[];stops=[];a=EventBarrier();b=EventBarrier()
        with self.assertRaises(ValueError):
            synchronize('group',2,lambda t,g:calls.append(t),a,b,reject,lambda:stops.append(True))
        self.assertTrue(a.aborted and b.aborted and stops)
        self.assertEqual(calls,[2])
    def test_independent_release_without_hanging(self):
        finished=threading.Event();wave=threading.Barrier(2);title=threading.Barrier(2)
        def work(k,barrier):
            self.assertIsNone(barrier)
            if k==1:self.assertTrue(finished.wait(4))
            if k==4:finished.set()
            return k
        with concurrent.futures.ThreadPoolExecutor(max_workers=2)as pool:
            fs=[pool.submit(synchronize,'independent',i,work,title,wave,lambda t:None,self.fail)for i in (1,2)]
            self.assertEqual([f.result()for f in fs],[[1,3,5],[2,4,6]])
    def test_estimates(self):
        def row(arm,rate):
            return dict(variant=arm,parts=[1,2,3,4,5,6],inputs=60,usable=20,outcomes={'death':2},resource=dict(sum_private_peak_observed=1999,minimum={'available':7800}),
                        usable_hz=rate,controlled_hz=rate*3,cpu_10k=10,cpu_total_10k=13,p95=32,p99=67,events={},wall=30,summary={'occupancy':[1,2,3]})
        z=aggregate([row('group',5),row('independent',8),row('independent',12),row('group',10)],'auto')
        self.assertEqual(z['group']['deaths'],4)
        self.assertEqual(z['independent']['vs_group']['measured'],[1.6,1.2])
        self.assertAlmostEqual(z['independent']['vs_group']['ratio'],(1.6*1.2)**.5)
if __name__=='__main__':unittest.main()
