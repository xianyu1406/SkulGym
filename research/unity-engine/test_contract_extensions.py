"""Small legal timing, clipping and sampling cases. No game or device required."""
import unittest
import numpy as np
from clock_phase import predict
from damage_audit import one
from native_point import view_delta

def hit(counter,red=7):
    slots=[7,3]
    start=dict(kills=0,enemyIds=slots,enemies=[7 if k==4 else 20 if k==17 else 0 for k in range(26)])
    end=dict(kills=1,enemyIds=[3],enemies=[14 if k==4 else 0 for k in range(13)])
    events=[]
    for i,d,v in [(7,10.,red),(3,6.,6.)]:
        for stage in ('draw_begin','draw_end','contact','after'):
            events.append(dict(receiver=str(i),phase=stage,rawResult='0',critical='0',value=str(v if stage=='after'else d)))
    return one(0,start,end,counter,events)

class Extend(unittest.TestCase):
    def test_phase(self):
        # The exact same time intervals can give a different step order,
        # even though the final number of callbacks is identical.
        self.assertEqual(predict(0,1,[.5,1.5,.5,.5]).tolist(),[0,2,0,1])
        self.assertEqual(predict(.75,1,[.5,1.5,.5,.5]).tolist(),[1,1,1,0])
        for n in [0.,np.nan,np.inf]:
            with self.assertRaises(RuntimeError):predict(0.,1.,[n,1.])
    def test_life_cost(self):
        r=hit(16)
        self.assertTrue(r['matches_capped']and r['positive_gap']and not r['counter_equals_contact'])
        self.assertEqual(sum(r['receiver']),13)
        self.assertTrue(hit(13)['counter_equals_contact'])
        self.assertEqual(hit(13,red=2),'unattributed_kill')
    def test_slot_origin(self):
        a=dict(kind='blank',health=22,first='a');b=dict(a,kind='copy')
        self.assertEqual(view_delta(a,b),['kind'])
        self.assertEqual(view_delta(a,dict(b,health=21)),['health','kind'])
