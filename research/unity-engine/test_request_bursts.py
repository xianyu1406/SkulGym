import math,unittest
from request_bursts import merge,calculate,phase_fraction,MIB


def make(i,a,b):return dict(id=i,enter=max(0,a-1),returned=a,callback=b)
class Bursts(unittest.TestCase):
    def test_nesting_and_touch(self):
        p=merge([make(2,3,4),make(1,2,8),make(3,8,9),make(4,11,None),make(5,10,10)],15)
        self.assertEqual(p,[dict(start=2,end=9,ids=[1,2,3],censored=False),dict(start=11,end=15,ids=[4],censored=True)])
    def test_future_leak(self):
        x=calculate([make(1,21,40)],0,100,1000,[1,20,30,40,50],[0,0,65*MIB,65*MIB,130*MIB])
        self.assertEqual(x["covered_events"],0);self.assertEqual(x["positive_events"],2)
        self.assertEqual(x["busy"],1);self.assertEqual(x["empty_clusters"],1)
    def test_shared(self):
        x=calculate([make(1,5,39),make(2,22,27)],0,200,1000,[0,10,20,30,40,100],[0,0,65*MIB,0,128*MIB,0])
        self.assertEqual(x["covered_events"],2);self.assertEqual(x["hit_clusters"],1)
        self.assertEqual(x["busy_ms"],34)
        self.assertEqual(x["events"][1]["direction"],"release")
        self.assertEqual([q["lead_ms"] for q in x["events"]],[5.,15.,25.,None])
    def test_idle(self):
        x=calculate([],0,27,1000,[8,10,17],[0,0,0])
        self.assertEqual(x["busy_ms"],0);self.assertIsNone(x["possible"][0]["fraction"])
    def test_invalid(self):
        for rows in [[make(1,5,7),make(1,3,4)],[make(1,4,3)],[make(1,9,12)]]:
            with self.assertRaises(ValueError):merge(rows,10)
        with self.assertRaises(ValueError):calculate([],0,10,10,[7,0],[0,0])
    def test_intervals(self):
        self.assertEqual(phase_fraction(50,250),.2);self.assertEqual(phase_fraction(5,2,2),1)
        self.assertEqual(phase_fraction(50,250,50),0)
        with self.assertRaises(ValueError):phase_fraction(1,0)
        with self.assertRaises(ValueError):phase_fraction(math.inf,10)
if __name__=="__main__":unittest.main()
