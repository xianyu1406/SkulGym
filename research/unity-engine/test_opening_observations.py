import unittest
from opening_observations import intervals,compute

def scenario():
    def phase(k,a,b):return dict(kind=k,begin=a,end=b,paused=0,native=.3,delivered=.3)
    return dict(id='z',role='test',stage='one',condition='fixture',frames=120,fixed=100,paused=20,
       seconds=2.,world_seconds=100/60,whole=4.,cpu=1.,private=12.,internal_gaps=0,
       crossing=dict(tick=91,seconds=1.5,physics=61),windows=[phase(0,70,92),phase(1,35,55)])
class Opening(unittest.TestCase):
    def test_segments(self):
        r=scenario();v=intervals(r)
        self.assertEqual((v['lead'],v['fade_out'],v['gap'],v['fade_in'],v['remainder']),(35,20,15,22,0))
        self.assertEqual((v['control_hz'],v['physical_hz'],v['inclusive_hz']),(60,50,30))
        r['crossing']=None
        self.assertIsNone(intervals(r)['wall'])
    def test_integrity(self):
        v=dict(schema=1,inputs='a'*64,trials=[scenario()],panels=[dict(labels=['z'],comparisons=[])])
        self.assertEqual(compute(v)['groups']['test/one/fixture']['samples'],1)
        v['trials'].append(scenario())
        with self.assertRaises(ValueError):compute(v)

    def test_duplicate_comparison(self):
        x=scenario();other=dict(x,id='w');pair=dict(a='z',b='w',projection=2)
        v=dict(schema=1,inputs='e'*64,trials=[x,other],panels=[dict(labels=['z','w'],comparisons=[pair,pair])])
        self.assertEqual(len(compute(v)['pairs']),1)
        v['panels'][0]['comparisons'][1]=dict(pair,projection=3)
        with self.assertRaises(ValueError):compute(v)
