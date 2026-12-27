import copy,unittest
from route_scales import summary,contrast,verify_report
class Timing(unittest.TestCase):
    def setUp(self):
        self.a=dict(width=1,case='run',mode='original',slot=1,controls=600,fixed=450,combat=300,cpu=2.,start=0.,end=2.,
             timer_in=0,timer_out=8,terminal='budget',meter='a',inclusive=8.,room=6)
        self.b=self.a|dict(mode='guarded',meter='b',timer_out=6,end=1.5)
    def test_decomposition(self):
        r=contrast([self.a],[self.b])
        self.assertAlmostEqual(r['controls'],4/3);self.assertAlmostEqual(r['timer_per_control'],.75);self.assertEqual(r['net'],1.)
        self.assertIsNone(r['width_efficiency'])
        self.assertAlmostEqual(contrast([self.b],[self.b])['width_efficiency'],1.)
    def test_reset(self):
        r=self.a|dict(timer_in=12)
        self.assertIsNone(summary([r])['net_timer_hz'])
        self.assertNotIn('net',contrast([r],[self.b]))
    def test_multiple(self):
        v=[self.b|dict(width=2),self.b|dict(width=2,slot=2,meter='c',start=.5,end=2.)]
        x=summary(v)
        self.assertEqual((x['active'],x['intervals'],x['active_hz'],x['observed_s']),(2.,3.,600.,12))
        with self.assertRaises(ValueError):summary(v[:1])
    def test_receipt(self):
        d=dict(schema='observed-session-scales/v1',runs=[dict(source='s',lanes=[self.a],totals=summary([self.a])),
            dict(source='z',lanes=[self.b],totals=summary([self.b]),comparison=dict(source='s',ratios=contrast([self.a],[self.b])))])
        self.assertEqual(verify_report(d),2)
        f=copy.deepcopy(d);f['runs'][1]['totals']['active_hz']=1234
        with self.assertRaises(ValueError):verify_report(f)
if __name__=='__main__':unittest.main()
