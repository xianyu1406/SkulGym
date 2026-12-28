import unittest

from test_dash_phase import sample
from dash_receipt import consent, difference


def trace(ground=False):
    r,tape=sample(15,airborne=not ground)
    for x in r.values():
        x.update(motorSample="1",seenGraph="2")
    return r,tape


class TestReceipt(unittest.TestCase):
    def test_direct(self):
        a,b=trace()
        d=consent(a,0,b)
        self.assertEqual((d["action"],d["suspended"],d["through"]),(8,5,9))
        self.assertAlmostEqual(d["x"][-1],2.1,places=5)
        q,c=trace(True)
        self.assertEqual(consent(q,0,c)["suspended"],0)

    def test_must_confirm(self):
        for k,v in (("left","1"),("right","1"),("held","0"),("ceiling","1"),("motorSample","0"),
                    ("damageTaken","3"),("seenGraph","4"),("head","b"),("room","0"),("x","22")):
            rows,b=trace()
            rows[3][k]=v
            self.assertIsNone(consent(rows,0,b),k)
        rows,b=trace();del rows[3]
        with self.assertRaises(ValueError):consent(rows,0,b)

    def test_multiple_requests(self):
        r,t=trace()
        for k in (32,16,64,128,512):
            t[2]=k;r[3]["held"]=str(k)
            self.assertIsNone(consent(r,0,t))

    def test_final_only(self):
        r,t=trace()
        self.assertIsNone(consent({k:v for k,v in r.items()if k<8},0,t[:8]))
        self.assertAlmostEqual(difference([1.,2.],[1.,2.000001]),.000001)
        with self.assertRaises(ValueError):difference([1.],[1.1])
        with self.assertRaises(ValueError):difference([1.],[1.,2.])
