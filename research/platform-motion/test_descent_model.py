import unittest
from descent_model import inspect,summary
from test_jump_witness import flat
from jump_witness import classify
from test_flight_projection import path
from descent_model import EXTENDED


class Descent(unittest.TestCase):
    def make(self):
        rows=flat()
        for r in rows:
            r.update(clock=1/60,width=.3,height=1.)
        rows[0].update(key=24,deck=1,vy=0.)
        rows[1].update(held=24)
        for j,r in enumerate(rows[1:],1):
            r.update(drop=1,ground_jump=0,y=-.1-j*(j+1)*20/3600,vy=-j*40/60)
        event=classify(rows,0)
        trial={k:path(7,first=3 if "carry"in k else 8)for k in EXTENDED}
        for p in trial.values():p[0].update(vy=-40/3600,drop=True,launch=False)
        return rows,[event],trial

    def test_offset(self):
        rows,e,trial=self.make()
        data=inspect("fixture",rows,{0:trial},e)["rows"]
        q=summary(data)["uniform"]
        self.assertEqual(q["n"],1)
        self.assertLess(q["offset_error"]["mean"],1.e-8)
        self.assertEqual(q["scored"]["carry"]["close"],1)
        self.assertEqual(q["scored"]["feedback"]["close"],0)

    def test_later_turn_is_separate(self):
        rows,e,trial=self.make()
        rows[1]["key"]=8|2
        rows[2]["held"]=8|2
        z=summary(inspect("turn",rows,{0:trial},[classify(rows,0)])["rows"])
        self.assertEqual(z["uniform"]["n"],0)
        self.assertEqual(z["steering"]["n"],1)

    def test_invisible_launch(self):
        rows,e,v=self.make()
        z=summary(inspect("absent",rows,{},e)["rows"])
        self.assertEqual(z["uniform"]["n"],1)
        self.assertEqual(z["uniform"]["measured"],0)

    def test_non_drop_changes_fail(self):
        rows,e,trial=self.make()
        for p in trial.values():p[0]["drop"]=False
        with self.assertRaises(ValueError):inspect("parity",rows,{0:trial},e)


if __name__=="__main__":unittest.main()
