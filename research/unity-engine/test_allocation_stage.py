import unittest
from allocation_stage import MIB, analyze, annotate, phase


def fake(areas, peaks=None, idle=None):
    levels=[]
    high=100*MIB
    for i,n in enumerate(peaks or [100]*len(areas)):
        high=max(high,n*MIB)
        levels.extend((i,j,5*i+j,n*MIB,high)for j in range(5))
    return (areas,idle or [True]*len(areas),[1]*len(areas),[0]*len(areas),levels,1000)


class TestStage(unittest.TestCase):
    def test_temporary(self):
        a=analyze(*fake(["present"]+["missing"]*3+["blocked"],[100,100,228,164,164]))
        self.assertEqual(a["runs"][0]["net"],64*MIB)
        self.assertEqual(a["new_high"]["missing"],128*MIB)
        self.assertEqual(a["stats"][1]["n"],2)
        self.assertEqual(a["stats"][1]["inside"],1)
        self.assertEqual(a["max_private"]["t"],2)

    def test_other_phases(self):
        self.assertEqual(phase(0,False,True),"missing")
        self.assertEqual(phase(3,True,True),"dialogue")
        self.assertEqual(phase(3,True,False),"blocked")
        a=analyze(*fake(["present"]*3,[100,228,164]))
        self.assertFalse(a["runs"])
        self.assertEqual(a["new_high"]["present"],128*MIB)
        self.assertEqual(a["stats"][2]["inside"],0)

    def test_uncertain_boundary(self):
        a=analyze(*fake(["missing"]*3,[100,132,132],[True,True,False]))
        s=a["stats"][1]
        self.assertEqual((s["n"],s["inside"],s["stable"]),(1,1,0))
        self.assertTrue(a["runs"][0]["censored"])
        self.assertNotIn("exit",a["runs"][0])

    def test_bad_counter(self):
        a=fake(["present"]*2)
        a[-2][3]=(0,3,3,101*MIB,100*MIB)
        with self.assertRaises(ValueError):analyze(*a)
        a=fake(["present"]*2)
        del a[-2][0]
        with self.assertRaises(ValueError):analyze(*a)
        a=fake(["present"]*2)
        del a[-2][-1]
        with self.assertRaises(ValueError):analyze(*a)

    def test_physics_and_tape(self):
        cols="tick room map requested blocked dialogue fixed fixedAfter globalDt".split()
        actor=[[0,1,0,1,1,0,4,4,0],[1,1,1,2,1,0,4,5,0]]
        a=annotate(actor,cols,[(1,),(2,)])
        self.assertEqual(a[1],[True,False])
        with self.assertRaises(ValueError):annotate(actor,cols,[(1,),(0,)])
        with self.assertRaises(ValueError):annotate(actor,cols,[(1,)])
