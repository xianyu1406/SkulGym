import unittest
from map_ending import pending_stage, attribute


def w(kind, p, scene="A", tick=2):
    return dict(kind=kind, pending=p, map=scene, tick=tick, room=1, done=tick, blocked=1, dialogue=0)


class TestStop(unittest.TestCase):
    def test_subphases(self):
        a=w("load-start",1)
        self.assertEqual(pending_stage([w("quit",0)])["phase"],"idle")
        self.assertEqual(pending_stage([a,w("observation",1),w("quit",1)])["phase"],"previous")
        b=w("observation",1,"",4)
        self.assertEqual(pending_stage([a,b,w("quit",1,"")])["phase"],"empty")
        self.assertEqual(pending_stage([a,w("quit",1,"C")])["phase"],"unresolved")
        s=pending_stage([a,b,w("observation",1,"A",5),w("quit",1,"A",10),w("load-end",0)])
        self.assertEqual((s["phase"],s["elapsed_visible"]),("reappeared",5))

    def test_negative(self):
        with self.assertRaises(ValueError):pending_stage([w("load-end",0),w("quit",0)])
        with self.assertRaises(ValueError):pending_stage([w("load-start",1),w("quit",0)])
        self.assertEqual(pending_stage([w("load-start",1),w("load-start",2),w("quit",2)])["phase"],"nested")

    def test_different_clocks(self):
        q=dict(during_application=False, after_control=True, after_quit=True,
               since_cleanup_start_ms=.01,since_cleanup_end_ms=.005)
        x=attribute([q,dict(q,since_cleanup_end_ms=-1),dict(q,since_cleanup_start_ms=None),
                     dict(q,after_quit=False),dict(q,during_application=True,after_control=False),
                     dict(q,after_control=False)])
        self.assertEqual([r["stage"] for r in x],
           ["after_cleanup","in_cleanup","after_request","before_quit","active","unresolved"])
