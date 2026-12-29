import copy
import gzip
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from update_interval import groups, stock, relation, gate_observation, scan, USE, evaluate


def data(length=14, rises=(1, 4, 9), actions=None):
    a = {k:np.zeros(length, dtype="f8") for k in (
        "held requested pressed released sampled room map gold bones interacting dialogue maxHp blocked hp taken "
        "shield before reading end").split()}
    a["room"][:] = 2
    a["before"][:] = np.arange(length)*80
    a["end"][:] = a["before"]+76
    a["reading"][:] = 3
    a["sampled"][:] = USE
    a["interacting"][:] = 41
    a["held"][list(rises) if actions is None else actions] = USE
    a["requested"][:] = a["held"]
    diff = np.diff(a["held"], prepend=0)
    a["pressed"][:] = np.maximum(diff,0)
    a["released"][:] = np.maximum(-diff,0)
    return a


def frames(a):
    rows = []
    for t in range(len(a["held"])):
        q = dict(frame=t,x=2.0,y=1.0,objectIds=[41],objectNames=["Object/Reward"],
                 stock=["new"],prices=[0],objects=[1.,2.,1,1,0,0],items=[],slots=[],essence="",
                 skull="primary",nextSkull="",upgrades=[],unlocked=[],quartz=0,darkQuartz=0)
        for k in ("room","gold","bones","interacting"):
            q[k] = int(a[k][t])
        for k in ("pressed","released","held"):
            q[k] = int(a[k][t-1]) if t else 0
        rows.append(q)
    return rows


def run(a, rows=None):
    if rows is None:
        rows = frames(a)
    with tempfile.TemporaryDirectory() as f:
        src = Path(f)/"example.gz"
        with gzip.open(src,"wt",encoding="utf8") as g:
            for q in rows:
                print(json.dumps(q),file=g)
        return scan(src,a,1000)


class Tests(unittest.TestCase):
    def test_current_endpoint_not_an_input(self):
        p = dict(t=2, perceived=60, end=100, before=51, uid=8, duration=1, epoch=1)
        c = dict(t=19, perceived=309, before=299, epoch=1, uid=3, available=True)
        g = gate_observation(p,c,1000)
        self.assertFalse(g["short_209"])
        self.assertTrue(g["boundary_short"])
        self.assertTrue(g["eligible"])
        self.assertTrue(gate_observation(p,dict(c,perceived=308),1000)["short_209"])
        self.assertFalse(gate_observation(p,dict(c,epoch=2),1000)["eligible"])
        self.assertFalse(gate_observation(p,dict(c,perceived=300),1000)["short_200"])
        self.assertTrue(gate_observation(p,dict(c,perceived=299),1000)["short_200"])
        self.assertIsNone(gate_observation(None,c,1))

    def test_invalid_clock_and_edges(self):
        a=data()
        for name in ("pressed","requested","sampled"):
            x=copy.deepcopy(a)
            x[name][:]=0
            with self.assertRaises(ValueError):
                groups(x)
        a["before"][4]=1
        with self.assertRaises(ValueError):
            run(a)

    def test_release_omission_is_not_a_hold(self):
        a=data()
        a["released"][5]=0
        v=run(a)
        self.assertEqual(v[1]["duration"],1)
        self.assertFalse(v[1]["through_release"])
        stats=evaluate(v)
        self.assertEqual(stats["release_missing"],1)
        self.assertEqual(stats["verified_release"]["all"]["n"],1)
        a["released"][6]=USE
        with self.assertRaises(ValueError):
            groups(a)

    def test_hold_and_truncated_last(self):
        a = data(actions=[1,2,3,6,13])
        r = run(a)
        self.assertEqual([x["status"] for x in r],["extended","previous_extended","truncated"])
        self.assertFalse(r[-1]["closed"])
        self.assertFalse(r[-1]["through_release"])
        self.assertEqual(run(data(rises=())),[])

    def test_observed_retry_only(self):
        a = data()
        r = run(a)
        self.assertTrue(r[1]["later"]["full_retry"])
        self.assertTrue(r[1]["gate"]["short_209"])
        self.assertFalse(r[1]["gate"]["original_short"])
        self.assertTrue(r[1]["later"]["review"]["competing"])
        self.assertFalse(r[-1]["later"]["horizon"]["next"]["closed"])
        seen = evaluate(r)
        self.assertEqual(seen["primary"]["sampled"]["n"],1)
        self.assertEqual(seen["primary"]["all"]["n"],2)
        self.assertEqual(evaluate([])["n"],0)
        s = run(a,frames(a)[0:6]+frames(a)[8:])
        self.assertTrue(s[1]["later"]["sampled_retry"])
        self.assertFalse(s[1]["later"]["full_retry"])

    def test_gap_between_sightings(self):
        a=data(86,(1,4,78))
        q=frames(a)
        r=run(a,q[:6]+q[78:])[1]["later"]
        self.assertTrue(r["retry"])
        self.assertFalse(r["sampled_retry"])
        self.assertFalse(r["horizon"]["120"]["closed"])

    def test_identity_and_location(self):
        q=frames(data())[0]
        m=stock(q,41)
        for field, val, result in (("x",2.1,"moved"),("x",2.002,"active"),("stock",["other"],"substitution"),
                                   ("objectNames",["none"],"substitution"),("prices",[5],"substitution"),
                                   ("objectIds",[],"absent"),("objects",[1,2,0,1,0,0],"inactive")):
            self.assertEqual(relation(m,stock(dict(q,**{field:val}),41)),result)
        with self.assertRaises(ValueError):
            stock(dict(q,objectIds=[41,41]),41)

    def test_missing_and_inactive(self):
        a=data()
        q=frames(a)
        q[1]["objectIds"]=[]
        q[4]["objects"][2]=0
        self.assertEqual([x["status"] for x in run(a,q)],["unlisted","not_available","eligible"])
        a["interacting"][1]=0
        self.assertEqual(run(a)[1]["status"],"previous_no_focus")

    def test_no_lookahead_leak(self):
        a = data()
        a["hp"][10:] = 10
        q=frames(a)
        q[10]["objectIds"]=[]
        r = run(a,q)
        self.assertTrue(r[1]["later"]["retry"])
        self.assertIsNone(r[1]["later"]["effect"])
        self.assertEqual(r[2]["later"]["first"]["hp_up"],1)
        self.assertEqual(r[2]["later"]["first"]["absent"],1)
        q[9]["slots"]=["gain"]
        w = run(a,q)
        self.assertEqual(w[1]["gate"],r[1]["gate"])
        self.assertFalse(w[1]["later"]["retry"])
        self.assertEqual(w[1]["later"]["effect"],5)

    def test_separate_epochs(self):
        a=data()
        a["map"][7]=2
        r=run(a)
        self.assertEqual(r[-1]["status"],"new_epoch")
        self.assertFalse(r[1]["later"]["next_same"])
        self.assertTrue(r[1]["later"]["new_scene"])
        self.assertEqual(r[1]["later"]["horizon"]["next"]["span"],2)

    def test_readback_offset(self):
        a=data()
        q=frames(a)
        del q[4]
        with self.assertRaises(ValueError):
            run(a,q)
        q=frames(a)
        q[4]["pressed"]=USE
        with self.assertRaises(ValueError):
            run(a,q)

    def test_recovery_cost(self):
        a=data(180,(1,39,134))
        a["before"][39:]=np.arange(141)*10 + 274
        a["end"][:]=a["before"]+9
        a["before"][2:39]=np.arange(37)*5+90
        a["end"][2:39]=a["before"][2:39]+4
        a["end"][1]=89
        a["taken"][40:]=3
        a["interacting"][41]=0
        w=run(a)[1]["later"]["review"]
        self.assertEqual(w["controls"],3)
        self.assertTrue(w["injury_before"] and w["focus_changed"] and w["arrived"])


if __name__=="__main__":
    unittest.main()
