from test_jump_witness import frame
from clock_alignment import adjacent,steady_horizontal,free_fall,confirmed,evaluate,summarize
import unittest


def regular():
    out=[]
    for i in range(4):
        a=frame(i,2,2,False)
        a.update(dx=5.,x=i*.025,vy=6.-.2*i,facing=1,body_live=True,wall=False,roof=False,stage="",evade=False,
                form="sample",width=.2,height=1.)
        out.append(a)
    return out


def alpha():
    return dict(has_master=True,has_effect=False,has_animation=False,has_projectile=False,
                global_dt=1/60,world_dt=1/60,master=.005)


class Transfer(unittest.TestCase):
    def test_slow(self):
        w=regular()
        self.assertTrue(confirmed(w))
        a=alpha();b=dict(a,master=.016)
        sample=evaluate(w,a,b,"slice","actor_slow")
        self.assertTrue(sample["steady"]and sample["fall"])
        for direction in ("horizontal","vertical"):
            error=sample[direction]
            self.assertLess(error["master"],1e-8)
            self.assertLess(error["master"],error["later_master"])
            self.assertGreater(error["fixed"],error["master"])
            self.assertNotIn("effect",error)
        s=summarize([sample,sample])
        self.assertEqual(s["steady"]["groups"],1)
        self.assertEqual(s["fall"]["n"],2)

    def test_no_future_rates_in_projection(self):
        a=regular();v=alpha();b=dict(v,master=1.)
        s=evaluate(a,v,b,"n","x")
        q=evaluate(a,v,v,"n","x")
        self.assertEqual(s["horizontal"]["master"],q["horizontal"]["master"])
        self.assertNotEqual(s["vertical"]["later_master"],q["vertical"]["later_master"])

    def test_cut(self):
        a=regular();a[2]["room"]=5
        self.assertFalse(confirmed(a))
        a=regular();a[1]["held"]=3
        self.assertFalse(confirmed(a))
        a=regular();a[1]["form"]="changed"
        self.assertFalse(confirmed(a))
        a=regular();a[-1]["height"]=1.1
        self.assertFalse(confirmed(a))

    def test_presence(self):
        a=regular();a[1]["wall"]=True
        self.assertFalse(steady_horizontal(a));self.assertFalse(free_fall(a))
        a=regular();a[1]["dx"]=6.
        self.assertFalse(steady_horizontal(a))
        a=regular();a[2]["stage"]="running"
        self.assertFalse(free_fall(a))
        self.assertEqual(summarize([])["continuous"]["n"],0)


if __name__=="__main__":
    unittest.main()
