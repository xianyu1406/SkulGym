from unittest import TestCase
import random,math
from phase_gate import feasible,status

def count(start,h,s):
    rows=[];time=start
    for dt in s:
        time+=dt;rows.append(math.floor(time/h))
    return rows
class PhaseTest(TestCase):
    def test_adjustment(self):
        v=[.5,1.5,.5,.5]
        self.assertEqual(feasible(.2,1,v),(0.,.5))
        self.assertEqual(status(.73,1,(0.,.5)),'different')
        self.assertEqual(status(.3,1,(0.,.5)),'compatible')
        self.assertEqual(status(.5,1,(0.,.5)),'uncertain')
        self.assertEqual(status(.5,1,(.5,1.),0),'compatible')
    def test_random(self):
        g=random.Random(13871)
        for _ in range(500):
            h=1/60;x=g.random()*h
            seq=[g.random()*.07+.0001 for k in range(25)]
            y=g.random()*h
            bounds=feasible(x,h,seq)
            self.assertEqual(status(y,h,bounds,0)=='compatible',count(x,h,seq)==count(y,h,seq))
            self.assertEqual(status(x,h,bounds,0),'compatible')
    def test_reject(self):
        for dt in (0,-.1,float('inf'),float('nan')):
            with self.assertRaises(ValueError):feasible(.5,1,[dt])
