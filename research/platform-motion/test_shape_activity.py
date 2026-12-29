import unittest
from shape_activity import estimate,old_projection,summary,projected_at,rates
from moving_exposure import segments
from test_moving_exposure import actor,draw,block
from threat_stream import BITS


class Timing(unittest.TestCase):
    def test_stationary_late(self):
        rows=draw()
        a,b,c,d=segments(rows)
        e=projected_at(rows,2,c,b)
        self.assertEqual([x[0]for x in e["touched"]],[1,2,3])
        self.assertEqual(e["cut"],"partial_visibility")
        self.assertEqual(e["through"],9)
        self.assertEqual(e["first"],1)
        self.assertFalse(b[0]["touches"])

    def test_activation(self):
        row=actor(1);row["box"]=[block(0,0)]
        self.assertIsNone(old_projection(row))
        row["box"]=[block(0,1)]
        q=old_projection(row)
        self.assertEqual(q["at"],1)
        row["flags"] |= 1<<BITS.index("invulnerable")
        self.assertIsNone(old_projection(row))

    def test_known_speed(self):
        prev=actor(0);prev["box"]=[block(3)]
        row=actor(1);row["box"]=[block(2,0,-1)]
        p,old,comparable=estimate(row,prev)
        self.assertTrue(comparable and p["linear"]and p["prior"])
        self.assertFalse(p["active"])
        self.assertIsNotNone(old)
        self.assertFalse(estimate(row,None)[2])

    def test_earliest_boundary(self):
        rows=draw()
        rows[3]["room"]=2
        _,b,c,_=segments(rows)
        r=projected_at(rows,2,c,b)
        self.assertEqual(r["through"],0)
        self.assertIsNone(r["first"])
        self.assertEqual(r["cut"],"different_room")

    def test_pulse_is_not_a_window(self):
        yes=dict(base={"alarm":True},outcome=dict(touched=[[1,2],[2,2]],through=6,
             first_between_7_15=False,first_between_16_60=False))
        a=rates([("p",yes),("p",yes),("a",yes)],"alarm")
        self.assertEqual(a["tp"],3)
        self.assertEqual(a["active_periods"],2)
        self.assertEqual(summary([])["full"],0)


if __name__=="__main__":unittest.main()
