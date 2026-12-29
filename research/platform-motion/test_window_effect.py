import unittest
from test_jump_witness import flat
from window_effect import outcome,credits,effect,grouped


def scene():
    f=flat()
    for i,r in enumerate(f):
        r.update(fight=True,actor=-9,present={-9},hp=20,taken=0)
    return f


class Allocation(unittest.TestCase):
    def test_same_target_before_exit(self):
        rows=scene()
        z=outcome(rows,0,-9,{0:[(-9,4),(-9,3)],2:[(-8,7)]},{"status":"paused"},4)
        self.assertEqual((z["hit"],z["first"],z["target_damage"],z["any_damage"]),(1,1,7,14))
        self.assertEqual(z["ground"]["t"],3)
        self.assertEqual(z["activation"],{"ground_jump":1})
        rows[1]["room"]=2
        z=outcome(rows,0,-9,{1:[(-9,5)]},{"status":"paused"},4)
        self.assertEqual(z["hit"],0)
        self.assertEqual(z["capped"],5)
        self.assertEqual(z["out"],1)

    def test_incomplete_and_death(self):
        rows=scene()
        q=outcome(rows,0,-9,{},{"status":"paused"},8)
        self.assertFalse(q["complete"])
        self.assertIsNone(q["hit"])
        x=outcome(rows,0,-9,{},{"status":"death","end":dict(room=1,hp=0,taken=20)},22)
        self.assertTrue(x["complete"])
        self.assertEqual((x["hit"],x["death"],x["harm"]),(0,5,20))

    def test_amount_is_not_sum(self):
        rows=scene()
        series=[dict(seq=1,room=1,tick=0,key=16,amount=3,credited=3,victim=-9),
                dict(seq=2,room=1,tick=1,key=0,amount=7,credited=10,victim=-9)]
        q=credits(series,rows)
        self.assertEqual(q[1],[(-9,7)])
        series[1]["credited"]=7
        with self.assertRaises(ValueError):credits(series,rows)

    def test_grouped_contrast(self):
        rows=scene()
        def case(arm,hit):
            r=outcome(rows,0,-9,{1:[(-9,hit)]}if hit else {},{"status":"paused"},4)
            return dict(short=r,extended=r,arm=arm,activated=arm,tag="a",room=1,actor=-9)
        values=[case(0,0),case(1,1)]
        q=effect(values)
        self.assertAlmostEqual(q["difference"],1.)
        self.assertAlmostEqual(q["centered"],1.)
        self.assertIsNone(effect(values[:1])["difference"])
        self.assertAlmostEqual(effect(values[:1])["centered"],.9)
        check=grouped([dict(eligible=2,source="s",allocations=values),dict(eligible=0,source="t",allocations=[])])
        self.assertEqual(check["windows"],1)
        self.assertEqual(check["zero"],1)
        self.assertEqual(check["without"]["s"]["n"],0)


if __name__=="__main__":unittest.main()
