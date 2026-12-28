import unittest
from air_handover import follow, forecasts, read_controls

def make(at, side=-1):
    return dict(tick=str(at), room="2", version="5", head="new" if at else "old", x=str(7+at/10),
        y="4.5", source="5", target="9", ground=str(int(at>=12)), age="13", movement="1",
        facing=str(side), vx="-5", vy="4", dx="0.08", dt="0.0167", width="0.22", action="",
        actorReady="1", inputLock="0", damageTaken=str(10 if at>=9 else 0), kills="1", ceiling="0",
        held=str(513 if at==1 else 1), mask=str(513 if not at else 1), sampled="262143",
        requested="0", to="-1", **{"from":"5" if at>=12 else "-1"})

def fixture():
    return 0, {k:make(k) for k in range(15)}, [513]+[1]*14, {(2,5,5):(7,10,2), (2,5,9):(4,7,4)}


class TestFlight(unittest.TestCase):
    def test_displacement_precedes_damage(self):
        e=follow(*fixture())
        self.assertEqual(e["outcome"], "return")
        self.assertEqual(e["changed_at"], 1)
        self.assertTrue(e["confirmed"])
        self.assertAlmostEqual(e["observed"]["8"]["command_dx"], -.8)
        self.assertEqual(e["first_loss"], 9)
        self.assertEqual(e["observed"]["8"]["hurt"], 0)
        self.assertEqual(e["initial_margin"], 0)

    def test_missing_never_imputed(self):
        j,rows,tape,geo=fixture()
        for err, field, value in [("scene","version","6"),("not_read_back","held","2"),("unavailable","inputLock","1")]:
            r={**rows,6:{**rows[6],field:value}}
            out=follow(j,r,tape,geo)
            self.assertEqual((out["outcome"],out["stop"],out["through"]), ("unknown",err,5))
            self.assertNotIn("8",out["observed"])
        del rows[4]
        self.assertEqual(follow(j,rows,tape,geo)["stop"], "gap")
        del rows[0]
        self.assertEqual(follow(j,rows,tape,geo)["phase"], "unobserved")

    def test_confirm_not_assumed(self):
        j, rows,tape,geo=fixture()
        for x in rows.values():
            x["head"]="old"
        e=follow(j,rows,tape,geo)
        self.assertFalse(e["confirmed"])
        trial=forecasts([e,{**e,"t":15}])
        self.assertTrue(all(x["history"] is None for x in trial))

    def test_exclude_current_future_and_cross_actor(self):
        e=follow(*fixture())
        sample=[e, {**e,"t":7}, {**e,"t":9,"form":"foreign"}, {**e,"t":16}]
        q=forecasts(sample)
        self.assertEqual([x["sources"] for x in q], [[],[],[0],[],[],[],[0,7],[0,7]])
        with self.assertRaises(ValueError):forecasts([e,e])

    def test_only_first_press_in_tape(self):
        j, rows, tape, geo=fixture()
        tape[1]=513
        rows[1]["mask"]="513"
        tape[4]=513
        del rows[4]
        self.assertEqual(read_controls(tape,rows.values(),10)[0],[0,4])
        rows[5]["mask"]="2"
        with self.assertRaises(ValueError):read_controls(tape,rows.values(),10)

    def test_geometry_and_age(self):
        j, rows, tape, geo=fixture()
        self.assertFalse(follow(j,rows,tape,{})["valid_edge"])
        rows[0]["age"]="120"
        self.assertFalse(follow(j,rows,tape,geo)["valid_edge"])
        rows[0]["age"]="0"
        rows[12]["from"]="-1"
        self.assertEqual(follow(j,rows,tape,geo)["outcome"],"unknown")

    def test_discard_unknown_control(self):
        j, rows,tape,geo=fixture()
        rows[1]["sampled"]="100"
        e=follow(j,rows,tape,geo)
        self.assertEqual((e["through"],e["outcome"],e["confirmed"]),(0,"unknown",False))
