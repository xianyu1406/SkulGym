import unittest
from aligned_arrivals import verify_offer,arrival,UNKNOWN

def row():
    q=dict(compared="1",changed="1",directTicks="35",prefixTicks="24",exposed="1",
        start="1",rawTarget="8",proposal="8",base="2",votes="2")
    for name,value,at in (("left",UNKNOWN,"3"),("center",10,"8"),("right",25,"1")):
        q[name+"Slack"]=str(value)
        q[name+"Ticks"]="46"
        q[name+"X"]="3.25"
        q[name]=at
    return q

class AlignmentTests(unittest.TestCase):
    def test_gate(self):
        verify_offer(row())
        for key,value in (("votes","3"),("changed","0"),("leftSlack","50"),("centerSlack","13"),
                          ("centerTicks","24"),("centerX","nan"),("rawTarget","-1"),("exposed","0")):
            with self.subTest(key=key):
                self.assertRaises(ValueError,verify_offer,dict(row(),**{key:value}))
        verify_offer(dict(row(),changed="0",centerSlack="0",votes="1",proposal="2"))

    def test_distinct_endpoint(self):
        q=dict(window=dict(confirmed_until=210),via=[[4,2],[8,1],[15,8],[19,6]])
        a=arrival(q,1,6,8)
        self.assertEqual((a["at"],a["returned"]),(15,8))
        self.assertEqual(a["bounds"],[15,15])
        self.assertEqual(arrival(q,1,8,6),dict(a,anchor=6,goal=8))
        self.assertRaises(ValueError,arrival,q,1,1,8)
        self.assertRaises(ValueError,arrival,dict(q,via=[[211,8]]),1,8,6)

    def test_right_censoring(self):
        a=arrival(dict(window=dict(confirmed_until=14),via=[]),1,6,8)
        self.assertEqual(a["bounds"],[15,240])
        self.assertTrue(a["unresolved"])
        b=arrival(dict(window=dict(confirmed_until=240),via=[[2,9]]),1,6,8)
        self.assertIsNone(b["at"])
        self.assertEqual(b["bounds"],[240,240])

if __name__=="__main__":
    unittest.main()
