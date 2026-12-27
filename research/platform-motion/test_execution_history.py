import unittest
from execution_history import is_retry, audit,compare_history


def event(t,**kwargs):
    body=dict(episode="r",tick=t,form="a",action="b",room=1,version=2,age=t+1,mask=16,first=t==1,prior="stayed",
              departed=False,later="another_input",group="other",predictions=dict(assume=1.,nested=.7,prior=.7,pooled=.7,mixture=.7))
    return dict(body,**kwargs)


def check(t,**kwargs):
    return dict(dict(episode="r",tick=t,narrow=".7",wide=".25",live=".25",mask=16,narrowCount="1",wideCount="2"),**kwargs)


class HistoryTest(unittest.TestCase):
    def test_order_and_identity(self):
        self.assertRaises(ValueError,audit,[event(1)],[])
        self.assertRaises(ValueError,audit,[],[check(1)])
        self.assertRaises(ValueError,audit,[event(1)],[check(1),check(1)])
        self.assertRaises(ValueError,audit,[event(1)],[check(1,mask=18)])
        self.assertRaises(ValueError,audit,[event(2),event(1)],[check(1),check(2)])
        self.assertRaises(ValueError,audit,[event(1)],[check(1,narrow="nan")])
        self.assertRaises(ValueError,audit,[event(1)],[check(1,wideCount=0)])

    def test_continuity(self):
        self.assertTrue(is_retry(event(1),event(4,age=4)))
        self.assertFalse(is_retry(event(1),event(4,age=3)))
        self.assertFalse(is_retry(None,event(1)))
        for key,value in [("action","c"),("form","c"),("version",3),("episode","s"),("room",2),("prior","unknown")]:
            with self.subTest(key=key):
                self.assertFalse(is_retry(event(1),event(4,**{key:value})))
        for y in (True,None):
            self.assertFalse(is_retry(event(1,departed=y),event(4)))
        self.assertFalse(is_retry(event(1,later="censored"),event(4)))

    def test_evidence_is_not_a_winner_filter(self):
        q=compare_history([event(1),event(4,departed=True,later=None)],[check(1,narrow=".71"),check(4)])
        self.assertFalse(q["matched"])
        self.assertEqual(q["live"]["r"]["narrow"]["differ"],2)
        self.assertEqual(q["live"]["r"]["wide"]["differ"],0)
        self.assertEqual(q["groups"]["after"]["start"]["stayed"],1)
        self.assertEqual(q["groups"]["after"]["repeat"]["n"],1)
        self.assertEqual(q["groups"]["after"]["repeat"]["stayed"],0)
        q=compare_history([event(1,departed=None,later=None)],[check(1)])
        self.assertEqual(q["missing"],1)
        self.assertIsNone(q["groups"]["all"]["all"]["models"]["wide"]["brier"])


if __name__=="__main__":
    unittest.main()
