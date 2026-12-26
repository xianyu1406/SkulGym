import concurrent.futures
import copy
from types import SimpleNamespace
import threading
import unittest
from staggered_boot import TitleGate,replay_window

class Safety(unittest.TestCase):
    def test_serial_attach(self):
        h=SimpleNamespace(entries=0,halted=threading.Event(),mutex=threading.RLock())
        g=TitleGate(h,1,0)
        def start(_):
            with g:
                with h.mutex:
                    h.entries+=1
        with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:list(pool.map(start,range(6)))
        args=dict(depth=1,gap=0,code='x',entries=g.history)
        self.assertEqual(replay_window(args,6,dict(cap=1,gap=0,code='x'))['depth'],1)
    def test_overlap(self):
        a=dict(order=1,enter=1,earlier=0,unready=1,seen_attached=2,done=7,completed=True,attached_when_done=2)
        b=dict(order=2,enter=3.5,earlier=1,unready=2,done=9,completed=True,attached_when_done=2)
        params=dict(cap=2,gap=1.25,code='v')
        def test(first,last):return replay_window(dict(depth=2,gap=1.25,code='v',entries=[first,last]),2,params)
        self.assertEqual(test(a,b)['overlap_s'],3.5)
        for changes in [dict(earlier=0),dict(enter=2.8),dict(enter=8),dict(unready=1),dict(attached_when_done=1),dict(done=2)]:
            with self.assertRaises(RuntimeError):test(a,dict(b,**changes))
    def test_stop_on_setup_failure(self):
        h=SimpleNamespace(entries=0,halted=threading.Event(),mutex=threading.RLock())
        g=TitleGate(h,2,1.25)
        with self.assertRaises(ValueError):
            with g:raise ValueError('canceled before creating game')
        self.assertTrue(h.halted.is_set())
        with self.assertRaises(RuntimeError):
            with g:pass
        for n,t in ((2,0),(1,.2),(3,1.5),(0,0)):
            with self.assertRaises(RuntimeError):TitleGate(h,n,t)

if __name__=='__main__':unittest.main()
