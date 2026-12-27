import unittest
import numpy as np
from episode_costs import interval_audit,total,vicinity,watermarks

class Costs(unittest.TestCase):
    def test_overlap(self):
        self.assertEqual(vicinity([1,0,1,0,0,0],1).astype(int).tolist(),[1,1,1,1,0,0])
        self.assertEqual(vicinity([0,0,0,0],10).sum(),0)
    def test_edges(self):
        m={k:np.zeros(5)for k in 'room roomAfter blocked dialogue interacting enemyCount'.split()}
        m.update(before=np.arange(0,50,10),end=np.arange(8,58,10),reading=np.ones(5),
            planning=np.ones(5),journal=np.ones(5),scale=np.array([0,0,1,1,1]))
        m['blocked'][0]=1;m['enemyCount'][2]=1;m['roomAfter'][4]=2
        y=interval_audit(m,2);q=total([y,y])
        self.assertEqual(q['overall']['time'],48)
        self.assertEqual(q['overall']['seconds']['gap'],8)
        self.assertEqual([r['n']for r in q['activity'].values()],[2,2,2,4])
        self.assertEqual(q['overlap']['room_0']['n'],2)
        self.assertEqual(q['overlap']['room_30']['n'],10)
        with self.assertRaises(Exception):interval_audit(dict(m,reading=np.full(5,20)),2)
    def test_memory(self):
        q=watermarks([dict(phase=k,room=j,n=2,peak=v)for k,j,v in
            [('boot',-1,100),('reset0',-1,125),('world1',1,155),('world2',2,111),('after_last_ack',-1,159)]])
        self.assertEqual([v['delta']for v in q['changes']],[100,25,30,4])
        self.assertEqual(q['highest'],159)
