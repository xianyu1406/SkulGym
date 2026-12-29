import unittest
from platform_return import trace,vector


def sample():
    x={}
    for t in range(20):
        d=5 if t<2 or 7<=t<10 else 2 if t==4 else 6 if t==12 else 8 if t>=16 else -1
        x[t]=dict(room=1,version=2,form="one",ready=True,ground=d>=0,deck=d,issued=0,held=0,goal=8,
            requested=True,fight=True,actor=6,top=t in (5,6,10),damage=2 if t>=8 else 0,kills=0)
    return x
def run(x,limit=18):return trace(x,5,8,6,limit,0)


class Return(unittest.TestCase):
    def test_goal_and_first_contact(self):
        a=run(sample())
        self.assertEqual((a["depart"],a["return_at"],a["alternative"],a["goal"]),(2,7,12,16))
        self.assertEqual(a["visits"],[[4,2],[7,5],[12,6],[16,8]])
        self.assertEqual(a["ceilings"],[5,10]);self.assertTrue(a["hit_before_return"])
        self.assertEqual(a["injury"],[[8,2]])
    def test_no_leak(self):
        x=sample();x.pop(5);r=run(x)
        self.assertEqual(r["interval"],[5,18]);self.assertEqual(r["status"],"gap")
        self.assertIsNone(r["return_at"])
    def test_boundaries(self):
        for field,value,status in [("room",4,"geometry"),("version",8,"geometry"),("ready",False,"blocked"),
                                   ("held",64,"input"),("ground",True,"missing_floor")]:
            x=sample();x[3][field]=value
            self.assertEqual(run(x)["status"],status)
    def test_retarget_and_swap(self):
        x=sample();x[5].update(form="two",actor=7,goal=9)
        a=run(x)
        self.assertEqual(a["goal"],16)
        self.assertTrue(a["retargeted_before_return"] and a["swap_before_return"])
        self.assertEqual(a["switches"],[5,6])
    def test_after_target(self):
        x=sample();x[4].update(deck=8)
        a=run(x);self.assertEqual(a["goal"],4);self.assertIsNone(a["return_at"])
        self.assertFalse(a["ceilings"])
    def test_format(self):
        z=dict(shape="spring",a="23",b="3.354625",c="1.29999924",d="")
        self.assertEqual(vector(z),("spring",23.,3.355,1.3))
        with self.assertRaises(ValueError):vector(dict(z,shape="segment"))
        with self.assertRaises(ValueError):vector(dict(z,d="0"))
    def test_horizon(self):
        a=run(sample(),10)
        self.assertEqual(a["interval"],[10,10]);self.assertIsNone(a["goal"]);self.assertEqual(a["status"],"complete")
if __name__=="__main__":unittest.main()
