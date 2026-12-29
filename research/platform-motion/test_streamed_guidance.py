import unittest
from streamed_guidance import repeated


class CallsAndTime(unittest.TestCase):
    def inputs(self):
        state=dict(tick=17, room=3, version=6, dash=1, evade=0, held=2, ground=1, air=0, ceiling=0, proposedMask=2)
        row=dict(tick=17, room=3, version=6, held=2, age=4, raw=2, after=2, lastDash=0,source=5,target=1,op=3)
        actual=[0]*17+[2]
        return [row,row.copy()],{17:state},actual,{17:dict(navCount=2,nav=2,issued=2)}

    def test_true_duplicate(self):
        positions,counts=repeated(*self.inputs())
        self.assertEqual(positions["n"],1)
        self.assertEqual(counts["count"],2)
        self.assertEqual(counts["extra"],1)
        self.assertEqual(counts["repeats"][0]["count"],2)

    def test_ambiguous_and_unbound(self):
        for change in (dict(after=1),dict(age=5),dict(target=4)):
            rows,data,keys,clock=self.inputs()
            rows[1].update(change)
            with self.assertRaises(ValueError):
                repeated(rows,data,keys,clock)
        for change in (dict(navCount=1),dict(nav=1),dict(issued=0)):
            rows,data,keys,clock=self.inputs()
            clock[17].update(change)
            with self.assertRaises(ValueError):
                repeated(rows,data,keys,clock)

    def test_clock(self):
        rows,data,keys,clock=self.inputs()
        rows[1]["tick"]=16
        data[16]=dict(data[17],tick=16)
        clock[16]=dict(navCount=1,nav=2,issued=0)
        with self.assertRaises(ValueError):
            repeated(rows,data,keys,clock)


if __name__=="__main__":
    unittest.main()
