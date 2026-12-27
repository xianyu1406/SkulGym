import unittest
import numpy as np
from engine_progress import first,to_actor,crossing
class Fake:
    num=10
    frequency=100
    def __init__(self):
        a=np.arange(self.num)
        self.values=dict(px=a+1,fixed=a*2,fixedNext=a*2+2,room=a>=6,roomNext=a>=5,
            stamp=a*100,endstamp=a*100+88,globalDt=np.ones(10)*.015)
    def __call__(self,key):
        return self.values.get(key,np.zeros(10))
class Arrival(unittest.TestCase):
    def test_boundary(self):
        t=Fake();q=crossing(t,dict(active=10))
        self.assertEqual(q['first'],5.88)
        self.assertEqual(q['steps'],20)
        self.assertEqual(q['crossings'][0]['step'],5)
        t.values['roomNext']=t('room')
        self.assertIsNone(crossing(t,dict(active=10))['first'])
    def test_offset(self):
        names='requested held sampled pressed released room roomAfter step_dt globalDt fixedDt scale fixedAfter fixed x y hp maxHp taken damage gold bones'
        a={k:np.zeros(10) for k in names.split()}
        a['tick']=np.arange(10);a['x']=np.arange(10)
        p=to_actor(Fake(),a,np.zeros((10,2,4)))
        self.assertIsNone(p['px']['first']);self.assertEqual(p['updates']['count'],10)
        self.assertEqual(p['roomNext'],dict(first=5,count=5))
        self.assertEqual(first([False,True]),dict(first=1,count=1))
