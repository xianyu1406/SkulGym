import unittest
import numpy as np
from host_load import cpu_proxy,compare

class Proxy(unittest.TestCase):
    def test_coexistent(self):
        def point(busy,ticks,sec,phase='a/b'):
            return dict(cpu=busy,sample_interval=sec,processes={'1':dict(cpu=ticks,pid=1,phase=phase)})
        z=cpu_proxy([point(0,1,0,'boot'),point(10,2,.5),point(10,3,.5),point(50,4,1.5)],1,4)
        self.assertEqual((z['excluded'],z['included'],z['negative'],z['seconds']),(1,2,1,2))
        self.assertAlmostEqual(z['residual'],15)
    def test_prefix(self):
        def line(x):
            return dict(first=np.array(x),also=np.array(x)),np.array([1.,2.,30.])
        v=line([0,0,0]);q=compare(v,line([0,0,1]))
        self.assertEqual(q['matched'],2)
        self.assertEqual(q['first'],['first','also'])
        self.assertEqual(q['matched_median'],1.5)
        self.assertIsNone(compare(v,line([1,0,0]))['matched_median'])
        self.assertEqual(compare(v,v)['matched'],3)
