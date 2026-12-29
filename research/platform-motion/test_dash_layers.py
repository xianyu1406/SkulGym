import unittest
from dash_layers import inspect, report, strata


def point(t, **changes):
    values = dict(t=t, key=34 if t == 0 else 0, held=34 if t == 1 else 0, mask=262143, room=1, graph=1,
                  actor=42, form="unknown", facing=-1, x=-t*.25, y=0, action="Dash" if t else "Move", phase=t/24,
                  ready=True, flag=False, immune=False, observable=True, wall=False, ground=True, metamorph=False,
                  usable=True, locked=False, taken=0, cd=0, guard_age=100, recorded=True, alert=False, fight=True,
                  reason="", side=1 if t == 0 else 0, previous=0)
    values.update(changes)
    return values


class DistinctDashLayers(unittest.TestCase):
    def inputs(self):
        return [point(i) for i in range(26)]

    def test_visible_move_without_guard(self):
        row = inspect(self.inputs(), 0)
        self.assertTrue(row["accepted7"])
        self.assertTrue(row["consistent"])
        self.assertTrue(row["unit7"])
        self.assertFalse(row["onset7"])
        self.assertEqual(row["first_unit"], 4)
        result = report([row])
        self.assertEqual(result["missing_but_moved"], 1)
        self.assertEqual(result["strict_directions"]["opposite"]["follows_key"], 0)
        self.assertEqual(result["strict_directions"]["opposite"]["follows_facing"], 1)
        self.assertEqual(strata([row], "form")["unknown"], result)

    def test_motion_restart(self):
        r = self.inputs()
        r[0].update(action="Dash", phase=.9)
        v = inspect(r, 0)
        self.assertEqual(v["restart"], 1)
        self.assertFalse(v["accepted7"])
        self.assertFalse(v["consistent"])
        self.assertTrue(v["motion7"])

    def test_existing_guard_and_independent_onsets(self):
        s = self.inputs()
        s[1]["flag"] = True
        s[3]["immune"] = True
        row = inspect(s, 0)
        self.assertEqual(row["first_guard"], 1)
        self.assertEqual(row["first_immune"], 3)
        s[0]["flag"] = True
        self.assertEqual(report([inspect(s, 0)])["complete_unprotected"], 0)

    def test_cut(self):
        for name, value, why in (("actor", 6, "actor"), ("graph", 10, "graph"), ("held", 2, "readback"),
                                 ("locked", True, "unavailable")):
            r = self.inputs()
            r[1][name] = value
            q = inspect(r, 0)
            self.assertFalse(q["ack"])
            self.assertEqual(q["reason_end"], why)
            self.assertEqual(report([q])["complete_unprotected"], 0)

    def test_no_confounded_direction(self):
        for name, val in (("wall", True), ("taken", 1), ("key", 16), ("key", 512)):
            r = self.inputs()
            r[2][name] = val
            r[3]["held"] = r[2]["key"]
            self.assertFalse(inspect(r, 0)["consistent"])

    def test_measurement_precedes_next_input(self):
        s = self.inputs()
        s[4]["key"] = 33
        q = inspect(s, 0)
        self.assertEqual(q["first_unit"], 4)
        self.assertEqual(q["n"], 4)
        self.assertEqual(q["reason_end"], "replacement")
        self.assertFalse(q["window"])


if __name__ == "__main__":
    unittest.main()
