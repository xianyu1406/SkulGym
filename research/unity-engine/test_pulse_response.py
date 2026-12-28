import unittest
from pulse_response import analyze,summarize,MIB


def span(net=128):
    def get(k,shift,delta):
        now=(200+shift)*MIB
        pool=(180+delta)*MIB
        high=max(now,(200+max(net,0))*MIB if k>=0 else now)
        return dict(index=20+k,start=1000+10*k,end=1002+10*k,before=now,after=now,initial_high=high,
            final_high=high,reserved=pool,allocated=pool-16*MIB,rss=180*MIB,managed=32*MIB,used=20*MIB,
            flag=2 if not k else 4,unstable=False)
    return dict(previous=get(-3,0,0),now=get(0,net,0),follow=[get(i,net,net if i>=2 else 0)for i in range(1,6)],
         tick=4,part="between",index=20,jump=net*MIB,gain=max(0,net*MIB))


class TimingTest(unittest.TestCase):
    def test_signed_response(self):
        both=[]
        for value in (128,-64):
            s=analyze(span(value),10**6)
            self.assertEqual(s["matching"]["reserved"],dict(mark=2,observed_us=22,change_bytes=value*MIB))
            self.assertIsNone(s["matching"]["managed"])
            self.assertEqual(s["previous_gap_us"],30)
            both.append(s)
        self.assertEqual(summarize(both)["reserved"],dict(at_initial=0,within_window=2,n=2))

    def test_no_imputed_followup(self):
        s=span()
        s["follow"]=s["follow"][:1]
        self.assertIsNone(analyze(s,1000)["matching"]["allocated"])
        self.assertEqual(summarize([])["managed"]["n"],0)

    def test_new_step_blocks_the_match(self):
        a=span()
        a["follow"][1]["flag"]|=2
        r=analyze(a,1000)
        self.assertEqual(r["interrupted_at"],2)
        self.assertIsNone(r["matching"]["reserved"])
        self.assertIn("reserved",r["follow"][2]["close"])

    def test_changing_sample(self):
        a=span()
        a["follow"][1]["unstable"]=True
        self.assertEqual(analyze(a,1000)["matching"]["reserved"]["mark"],3)
        a["previous"]["unstable"]=True
        self.assertIsNone(analyze(a,1000)["matching"]["reserved"])

    def test_reject_invalid_time_and_inputs(self):
        for bad in (None,dict(span(),index=99),dict(span(),tick=2)):
            self.assertRaises(ValueError,analyze,bad,1000)
        for change in (dict(start=0),dict(initial_high=0),dict(reserved=-1),dict(index=8)):
            q=span()
            q["follow"][0].update(change)
            self.assertRaises(ValueError,analyze,q,1000)
        self.assertRaises(ValueError,analyze,span(),0)

    def test_tolerance_is_not_signless(self):
        a=span(-32)
        for v in a["follow"]:
            v["reserved"]+=2*MIB
        self.assertIsNone(analyze(a,1000)["matching"]["reserved"])
        self.assertIsNotNone(analyze(a,1000,2*MIB)["matching"]["reserved"])


if __name__=="__main__":
    unittest.main()
