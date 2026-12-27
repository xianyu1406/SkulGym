from replication_cost import qualify
import unittest
def point(n,cost,rate,go=True):
    return dict(case='a',qualified=True,advance=go,summary=dict(controls_hz=rate,exposed=rate,cold=rate,cpu10k=cost,
          mean_lane_p99=cost,width=n,all_confirmed=True,pressure=False))
class Followup(unittest.TestCase):
    def test_retained(self):
        b=point(2,1,10);x=point(3,1.1,14)
        self.assertTrue(qualify(b,point(3,1.3,13,False),x,b,x)['eligible'])
        self.assertFalse(qualify(b,point(3,2,13,False),x,b,x)['eligible'])
        self.assertFalse(qualify(b,x,x,b,point(3,1.1,14,False))['eligible'])
        self.assertFalse(qualify(b,x,x,b,point(3,1.1,10))['eligible'])
