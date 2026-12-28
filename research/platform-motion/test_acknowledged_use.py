import unittest
from acknowledged_use import lookup,decisions
from action_outcomes import f32

def inputs(mode):
    a=[dict(tick=str(i),mask="0",held="0",focus="-37",room="1",sampled="262143")for i in range(41)]
    a[0]["mask"]="2048"
    a[1]["held"]="2048"
    h=[dict(tick="0",code="press-out",target="-37"),dict(tick="0",code="press2",seconds="4.18")]
    q0=dict(tick="0",last="-40",previous="0",room="1",now="4",original="-60",ack="-1",object="0",
          later="-60",effective="-60",before="1",after="1")
    q1=dict(tick="40",last="0",previous="0",room="1",now="4.21",original="4",ack="0",object="-37",
          later="4.18",effective="4"if mode=="observe"else"4.18",before="1",after="0")
    pre=[q0,q1]
    rows=[dict(tick=q["tick"],last=q["last"],previous=q["previous"],clock=q["now"],former=q["effective"],
            fire=q["before"if mode=="observe"else"after"])for q in pre]
    return a,h,pre,rows


class TestUseReceipt(unittest.TestCase):
    def test_control_and_challenger(self):
        for mode in ("apply","observe"):
            a,h,pre,rows=inputs(mode)
            p=lookup(h,a)
            self.assertEqual(p,{0:(1,-37,f32(4.18))})
            given,=decisions(pre,rows,a,p,mode)
            self.assertEqual(given["applied"],mode=="apply")

    def test_clock_without_return_unknown(self):
        a,h,pre,rows=inputs("apply")
        for logs in (h[1:],h[:1],list(reversed(h))):
            self.assertFalse(lookup(logs,a))
        a[1]["held"]="0"
        self.assertFalse(lookup(h,a))

    def test_unearned_receipt(self):
        for field,value in (("before","0"),("after","1"),("ack","-1"),("original","3.98"),("object","17"),
                            ("later","4.12"),("effective","4")):
            a,h,proposals,rows=inputs("apply")
            proposals[1][field]=value
            with self.assertRaises(ValueError):decisions(proposals,rows,a,lookup(h,a),"apply")
