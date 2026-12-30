import json
import unittest

from flight_review import projected,track,embed


def raw(t,key):
    p=dict(age=1,deck=0,key=key,jump=-1,dash=-1,score=2,path=[(key,1.0,2.0)])
    return dict(when=t,actual=1,chosen=p,kept=False,tried=False,suffix=None,offered=2,
                 reasons=[],target=1.,aim=1.,deviation=None,cost=22)


class ProjectionTests(unittest.TestCase):
    def test_cannot_project_later_fact(self):
        item=dict(log=[raw(10,1),raw(11,2)],stop="different",common=1)
        rendered=track(item,10,[1,1,1],3)
        self.assertEqual((len(rendered["v"]),rendered["n"]),(2,1))
        item["log"].append(raw(12,1))
        with self.assertRaisesRegex(ValueError,"continuation"):track(item,10,[1,1,1],3)

    def test_missing_action(self):
        candidate=raw(17,1)["chosen"]
        candidate["dash"]=0
        with self.assertRaisesRegex(ValueError,"schedule"):projected(candidate)

    def test_payload_is_not_markup(self):
        original=[{"form":"</script>&\u2028<>"}]
        result=embed("__SCENES__",original)
        self.assertFalse(any(a in result for a in ("<",">","&","\u2028")))
        self.assertEqual(json.loads(result),original)

    def test_no_imputed_trace(self):
        v=raw(31,1)
        v.update(chosen=None,offered=None)
        result=track(dict(log=[v],stop="no_plan",common=0),31,[1,2],2)
        self.assertIsNone(result["v"][0]["plan"])

    def test_bad_action_reference(self):
        item=dict(log=[raw(10,1)],stop="window",common=1)
        with self.assertRaisesRegex(ValueError,"decision alignment"):track(item,10,[2],1)


if __name__=="__main__":
    unittest.main()
