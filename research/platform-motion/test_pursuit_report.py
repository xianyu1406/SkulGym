import io
import unittest
from copy import deepcopy
from pursuit_report import rank,count_bytes,BRANCH,DECISION,DETAILS,VALUES,decode_decision
from actuation_fit import Rates


def trace():
    q=dict.fromkeys(VALUES,0)
    q.update(first=23,steps=22,surface=0,landing=1)
    now=dict(q,first=5,steps=42,contacts=6,launched=1,landing=42)
    wait=dict(now,first=7,contacts=4,steps=44,landing=44)
    return [dict(q) for _ in range(6)]+[dict(now) for _ in range(6)]+[dict(wait) for _ in range(18)]


class Forecasts(unittest.TestCase):
    def test_six_branches(self):
        rows=trace()
        self.assertEqual(rank(rows),("Pass",-1,-1))
        rows[11]["roof"]=1
        self.assertEqual(rank(rows),("HardContact",5,-1))
        rows=trace()
        rows[10]["surface"]=2
        self.assertEqual(rank(rows),("ChangesSupport",4,-1))
        rows=trace()
        rows[9]["high"]=1
        self.assertEqual(rank(rows),("NewThreat",3,-1))
        rows[3]["high"]=1
        self.assertEqual(rank(rows),("Pass",-1,-1))

    def test_alternative(self):
        rows=trace()
        for i in range(18,24):rows[i].update(first=4,contacts=7)
        self.assertEqual(rank(rows),("CanWait",-1,4))
        rows[18]["terrain"]=1
        self.assertEqual(rank(rows),("Pass",-1,-1))
        rows[0].update(first=5,contacts=1)
        self.assertEqual(rank(rows),("NoEarlier",0,-1))
        rows[0].update(first=8,contacts=7)
        self.assertEqual(rank(rows),("LostWindow",0,-1))

    def test_expiry(self):
        rows=trace()
        rows[6]["landing"]=-1
        self.assertEqual(rank(rows),("OpenEnd",0,-1))
        rows[6]["launched"]=0
        self.assertEqual(rank(rows),("NoLaunch",0,-1))
        with self.assertRaises(ValueError):rank(rows[:-1])

    def test_validate_wire(self):
        y=trace()
        r=dict(code=0,tested=30,steps=sum(i["steps"]for i in y),key=17,branch=-1,wait=-1,
            advance=18,openings=6,first=42,last=42,support=0,suggested=1,work=75)
        raw=DECISION.pack(*(r[k]for k in DETAILS))+b"".join(BRANCH.pack(*(n[k]for k in VALUES))for n in y)
        self.assertEqual(decode_decision(io.BytesIO(raw),1,1)["reason"],"Pass")
        with self.assertRaises(ValueError):decode_decision(io.BytesIO(raw),2,1)
        with self.assertRaises(ValueError):decode_decision(io.BytesIO(raw[:-1]),1,1)

    def test_fitted_groups(self):
        r=Rates()
        for j in range(4):r.consume(dict(blocked=False,state="opaque"),1)
        a=count_bytes(r.export())
        self.assertTrue(a.startswith(b"SGRATES1"))
        altered=deepcopy(r.export());altered[0][-1]+=1
        with self.assertRaises(ValueError):count_bytes(altered)


if __name__=="__main__":unittest.main()
