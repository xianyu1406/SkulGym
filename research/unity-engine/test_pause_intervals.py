import unittest
import numpy as np
from pause_intervals import intervals,groups,examine

class Waits(unittest.TestCase):
    def test_closed(self):
        self.assertEqual(intervals([1,1,0,1]),[(0,2),(3,4)])
    def test_signal(self):
        m={k:np.zeros(5)for k in 'map room roomAfter pressed fixed fixedAfter held'.split()}
        m.update(before=np.arange(5)*10,end=np.arange(5)*10+7,why=[1,2,2,3,0],globalDt=np.array([0,0,0,.1,.1]))
        m['held'][2]=4
        q=examine(m,100,{0:'',1:'read release prompt',2:'hold release 4 yes',3:'recheck release'})
        self.assertEqual((q['holds'][0]['delay'],q['holds'][0]['retry_time']),(.2,.3))
        self.assertEqual(q['pauses'][0]['seconds'],.3)
    def test_missing(self):
        items=[dict(case='x',label='z',slot=i,pauses=[dict(room=1,map='m',steps=20+i,seconds=.1,left=False,right=False)])for i in range(3)]
        self.assertEqual(groups(items)['clock_lower'],1)
        items[2]['pauses'][0]['map']='n'
        self.assertEqual(groups(items)['skipped']['coverage_segments'],3)
        self.assertEqual(groups(items,False)['clock_lower'],1)
