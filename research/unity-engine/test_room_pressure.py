import unittest
import numpy as np
from room_pressure import concentration,longest,raw_rooms

class Retention(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(longest([1,0,1,1]),dict(n=2,start=2))
        self.assertEqual(longest([])['n'],0)
        self.assertEqual(concentration(np.array([0,2,2,7,5]))['n'],3)
    def test_end(self):
        a={k:np.zeros(6)for k in 'taken damage hp maxHp kills shield held requested unity bind blocked dialogue interacting pressed footX skull second'.split()}
        a.update(tick=np.arange(6),before=np.arange(6),end=np.arange(6)+1,room=np.array([1,1,2,2,2,2]),hp=np.full(6,3),
                 scale=np.ones(6),enemyCount=np.ones(6),sampled=np.full(6,(1<<18)-1),taken=np.array([0,0,2,2,2,2]))
        last=dict(frame=6,hp=0,taken=5,damage=4,kills=0,shield=0,maxHp=3,skull='a',nextSkull='b')
        records=raw_rooms(a,1,{0:'x'},last,[dict(frame=1,room=1)])
        self.assertEqual([(r['measures']['incoming'],r['measures']['outgoing'])for r in records],[(2,0),(3,4)])
        self.assertEqual(records[1]['after']['hp'],0)
        self.assertIsNone(records[1]['first_roster'])
