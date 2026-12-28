import unittest

from anticipate_swap import visible_pair, propose, audit, aggregate, learn
from test_air_handover import fixture
from air_handover import follow


def sample():
    e=follow(*fixture())
    return e

def history():
    return [dict(t=k, z=-.8, half=.12, phase="ground") for k in (0,10)]


class TestForecast(unittest.TestCase):
    def test_mirror_and_ground_transfer(self):
        e=sample()
        left=propose({**e,"t":20},history())
        self.assertTrue(left["warn"])
        self.assertAlmostEqual(left["predictions"]["both"],.8)
        self.assertEqual(left["predictions"]["air"],0)
        right=propose({**e,"t":20,"facing":1,"side":1,"x":4},history())
        self.assertTrue(right["warn"])
        self.assertAlmostEqual(right["predictions"]["ground"],-.8)
        self.assertFalse(propose({**e,"t":20,"x":5},history())["warn"])

    def test_never_backfill(self):
        e=sample()
        with self.assertRaises(ValueError):propose({**e,"t":18},history())
        self.assertFalse(propose({**e,"t":20},history()[:1])["warn"])
        self.assertFalse(propose({**e,"t":20,"side":0},history())["warn"])

    def test_stale_holdout(self):
        e={**sample(),"t":150}
        v=dict(frame=90,room=2,skull="old",nextSkull="new",sensorError=False)
        self.assertEqual(visible_pair(e,-1,v),"new")
        for key,val in (("frame",89),("room",3),("skull","other"),("frame",151),("sensorError",True)):
            self.assertIsNone(visible_pair(e,-1,{**v,key:val}))
        self.assertIsNone(visible_pair(e,90,v))
        self.assertIsNone(visible_pair(e,0,None))

    def test_no_peeking_at_next_form_or_contact(self):
        e=sample()
        previous=[{**e,"t":j,"phase":"ground"} for j in (0,10)]
        v=[dict(frame=19,room=2,skull="old",nextSkull="new")]
        a= audit(previous+[{**e,"t":20}],v)[0]
        b= audit(previous+[{**e,"t":20,"following":"other","outcome":"target","observed":{}}],v)[0]
        self.assertTrue(a["warn"] and b["warn"])
        self.assertEqual(a["predictions"],b["predictions"])
        self.assertEqual(a["sources"],[0,10])
        self.assertFalse(audit(previous+[{**e,"t":20}],[])[0]["warn"])
        self.assertFalse(audit(previous+[dict(t=19,phase="unobserved"),{**e,"t":20}],v)[0]["warn"])

    def test_lost_and_unobservable_events(self):
        e=sample()
        prior=[{**e,"t":t,"phase":"ground"} for t in (0,10)]
        v=[dict(frame=20,room=2,skull="old",nextSkull="new")]
        a=audit(prior+[{**e,"t":20}],v)
        unknown=[{**a[0],"valid":False}]
        r=aggregate(dict(one=dict(rows=a), two=dict(rows=unknown)))
        self.assertEqual((r["events"], r["unknown_after_warning"], r["confusion"]["tp"]), (1,1,1))
        self.assertFalse(r["screen"])
        self.assertEqual(aggregate({})["events"],0)
        self.assertIsNone(learn({**e,"confirmed":False}))
