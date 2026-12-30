import struct
import unittest

from retained_clock import FIELDS, HEAD, MODES, ROW, analyze, audit_run, link, movements, read_case


def sample():
    return [
        dict(age=0,held=0,previous=-1,scheduled=-1,candidate=0,started=0,
             landing=2,leap=1,boost=-1,key=2,reached=-1,paid=1,work=9,
             query=1,chosen=1,valid=1,retained=0,before=-1.,price=5.,
             remaining=5.,after=4.,x=1.,y=2.,vy=0.,ticks=7),
        dict(age=1,held=2,previous=0,scheduled=2,candidate=-1,started=0,
             landing=2,leap=1,boost=-1,key=18,reached=0,paid=3,work=0,
             query=0,chosen=0,valid=0,retained=0,before=4.,price=-1.,
             remaining=4.,after=1.,x=2.,y=3.,vy=-1.,ticks=0),
    ]


def packed():
    data=struct.pack("<qi",1000000,5)
    for i,mode in enumerate(MODES):
        rows=sample()
        if mode=="carry":rows[1].update(query=1,retained=1,valid=1,candidate=0,price=4.)
        if mode=="every":rows[1].update(query=1,chosen=1,valid=1,started=1,candidate=0,price=4.)
        data+=HEAD.pack(i,2,2,0,2,1,-1,5.,0,2,1+rows[1]["query"],9,4,2)
        for row in rows:
            data+=ROW.pack(*(row[key]for key in FIELDS))
    return data


class CertificateTest(unittest.TestCase):
    def test_keeps_absolute_key_on_tie(self):
        arms=read_case(packed(),dict(held=0))
        earlier=dict(selected=dict(deck=0,age=2,key=2,jump=1,dash=-1,score=5.),
                     trajectory=[[2,2.,3.],[18,3.,4.]])
        self.assertTrue(link(arms,earlier))
        totals=analyze([arms])
        self.assertEqual(totals["carry"]["events"],dict(held=1))
        self.assertEqual(totals["every"]["events"],dict(accepted=1))
        self.assertEqual(totals["period"]["launched"],1)
        self.assertEqual(arms["period"]["elapsed_us"],7.)
        earlier["trajectory"][0][1]=2.01
        with self.assertRaisesRegex(ValueError,"positions"):link(arms,earlier)

    def test_requires_matching_input_and_end(self):
        with self.assertRaisesRegex(ValueError,"initial key"):read_case(packed(),dict(held=1))
        with self.assertRaisesRegex(ValueError,"trailing"):read_case(packed()+b"!",dict(held=0))

    def test_inferior_new_solve_does_not_override(self):
        trace=sample()
        trace[1].update(query=1,chosen=1,candidate=0,valid=1,price=5.,started=1,remaining=5.,after=2.)
        self.assertEqual(audit_run("every",5,trace),4)
        with self.assertRaisesRegex(ValueError,"selection price"):audit_run("carry",5,trace)
        self.assertEqual(movements(dict(log=trace))["more_cost"],1)

    def test_prior_suffix_valid_on_miss(self):
        trace=sample()
        trace[1].update(query=1,retained=1)
        self.assertEqual(audit_run("carry",5,trace),4)
        self.assertEqual(movements(dict(log=trace)),dict(no_candidate=1,held=1))

    def test_reject_drift_resource_and_time_tampering(self):
        for prop,value in [("landing",3),("leap",2),("key",2),("after",2),
                           ("paid",2),("age",2),("before",5),("held",1),("reached",-1)]:
            with self.subTest(prop):
                trace=sample()
                trace[1][prop]=value
                with self.assertRaises(ValueError):audit_run("period",5,trace)

    def test_velocities_alone_cannot_authorize_early_periodic_solve(self):
        trace=sample()
        trace[1].update(query=1,retained=1,work=1)
        with self.assertRaisesRegex(ValueError,"grid"):audit_run("period_carry",5,trace)

    def test_missing_initial_plan_not_counted_as_contact(self):
        data=struct.pack("<qi",1000000,5)
        for i in range(5):
            row=sample()[0]
            row.update(candidate=-1,started=-1,landing=-1,leap=-1,key=-1,paid=0,
                       chosen=0,valid=0,price=-1,remaining=-1,after=-1)
            data+=HEAD.pack(i,0,-1,-1,-1,-1,-1,-1,-1,0,1,9,0,1)
            data+=ROW.pack(*(row[key]for key in FIELDS))
        runs=read_case(data,dict(held=0))
        self.assertTrue(link(runs,dict(selected=None)))
        summary=analyze([runs])["carry"]
        self.assertEqual((summary["plans"],summary["stops"],summary["surged"]),(0,{"initial":1},0))


if __name__=="__main__":
    unittest.main()
