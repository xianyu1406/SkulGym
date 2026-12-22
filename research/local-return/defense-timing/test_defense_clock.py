import unittest,random,math
from defense_clock import *
from opening_resources import *
from readiness import compute,histories,standardize
class Tests(unittest.TestCase):
    def make(self,command=3,size=82):
        x=np.full(size+1,LIVE,dtype='u2')
        x[command]|=DASH|DEFEND
        x[command+1]|=ACK
        x[command+1:command+8]|=COVER|POSE
        x[command+4]|=PROJECT
        return x
    def test_endpoints(self):
        for lag in (12,13,24,25,48,49):
            a=self.make();a[3+lag]|=INJURY
            q=parse(a,[3.])
            self.assertEqual(q['legacy']['paid'],int(lag==12))
            self.assertEqual(q['forward']['first24']['hit'],int(12<lag<=24))
            self.assertEqual(q['forward']['first48']['hit'],int(12<lag<=48))
            if lag==13:self.assertEqual(q['expiry']['first48']['within_12'],1)
            if lag==25:self.assertEqual(q['expiry']['first48']['later'],1)
    def test_clock_order(self):
        for lag in (2,12,13,19,20,21):
            a=self.make();a[3+lag]|=SWAP;a[23]|=INJURY
            q=parse(a,[1.])
            self.assertEqual(q['forward']['first48']['competing'],int(lag<20))
            self.assertEqual(q['forward']['any48']['hit'],1)
    def test_repeat(self):
        for lag in (1,3,6,12,13):
            a=self.make();a[3+lag]|=DASH
            summary=parse(a,[])['legacy']
            self.assertEqual(summary['protected'],int(lag in (1,13)))
        a=self.make();a[2]|=DASH
        self.assertEqual(parse(a,[])['legacy']['starts'],0)
    def test_censoring(self):
        for flag in (0,TERMINAL,LIVE|NEW,LIVE):
            a=self.make();a[22]=flag|INJURY
            q=parse(a,[5])['forward']['first48']
            self.assertEqual(q['hit'],int(flag in (TERMINAL,LIVE)))
            self.assertEqual(q['censored'],int(flag not in (TERMINAL,LIVE)))
        a=self.make(size=26);a[-1]=TERMINAL|INJURY
        self.assertEqual(parse(a,[5])['forward']['first48']['hit'],1)
    def test_individual_and_rolling_agree(self):
        rng=random.Random(229)
        for _ in range(90):
            a=np.full(245,LIVE,dtype='u2')
            for bit,p in [(INJURY,.2),(DASH,.05),(SWAP,.02),(NEW,.015),(DREADY,.05),(SREADY,.02),(HOSTILE,.4),(HAZARD,.15),(COVER,.2)]:
                for j in range(1,244):
                    if rng.random()<p:a[j]|=bit
            for j in range(6):a[rng.randrange(1,244)]=0
            a[-1]=TERMINAL|INJURY
            amounts=np.ones(int(((a&INJURY)>0).sum()))
            q=parse(a,amounts);r=compute(a,amounts,q)
            h,k,d,c,enough,prior=histories(a)
            for i,step in enumerate(h):
                step=int(step)
                if step<60:known=False
                else:known=all(a[q]&LIVE and not a[q+1]&NEW for q in range(step-60,step))
                self.assertEqual(known,enough[i])
                if known:
                    self.assertEqual(bool(prior[i]),bool(np.any(edges(a)[step-60:step-12])))
    def test_opportunities(self):
        s=np.full(15,LIVE|HOSTILE,dtype='u2')
        x=np.zeros((15,len(NAMES)),'f4')
        x[:,2]=100;x[:,0]=1;x[11:,0]=2;x[11:,1]=75
        x[1:3,7]=1;x[9,7]=1;x[8,7]=1;x[8:10,8]=10
        s[5]|=ATTACK;s[11]|=NEW
        q=analyze(s,x)['encounter']
        self.assertEqual((q['opportunities'],q['visible'],q['used']),(2,1,1))
        self.assertEqual(analyze(np.array([LIVE,TERMINAL]),np.empty((0,len(NAMES)))),{'entry':None})
    def test_first_budget(self):
        s=np.full(1810,LIVE|HOSTILE,dtype='u2')
        s[0:5]=0;s[10]=0;s[102]=LIVE|NEW
        x=np.zeros((1802,len(NAMES)),'f4');x[97:,0]=1;x[:,2]=50
        m=analyze(s,x)
        self.assertEqual(m['entry'],5);self.assertEqual(m['budget']['active'],1800)
        self.assertEqual(m['encounter']['unavailable'],1)
    def test_strata(self):
        r={'a':dict(tier=1,wallet='u',traits='zero'),'b':dict(tier=1,wallet='u',traits='full'),
            'c':dict(tier=1,wallet='v',traits='zero'),'d':dict(tier=1,wallet='v',traits='full')}
        t=strata(r,{'a':0,'b':1,'c':1},0)
        self.assertEqual(t['comparable'],1);self.assertEqual(t['macro_delta'],-1)
        self.assertEqual(t['plan_lower'],-.5);self.assertEqual(t['plan_upper'],0)
        u=strata(r,{'a':0,'b':1,'c':1,'d':0})
        self.assertEqual(u['plan_lower'],u['plan_upper'])
    def test_overlap(self):
        # A-only and B-only domains must not influence the standardized result.
        k=np.array([0,1,1,0,0,1,0,1]);z=np.array([0,0,0,1,1,1,2,3]);event=np.array([1,0,1,0,0,1,1,0],bool)
        t=standardize(z,k,event)
        self.assertEqual(t['n'],2);self.assertEqual(t['support_a'],3);self.assertAlmostEqual(t['delta'],-250.)
        v=standardize(np.arange(8),k,event)
        self.assertIsNone(v['delta'])
    def test_separate_stores(self):
        def row(i,r,g):return dict(domain=r,market=True,positive_prices=[5],gold=g,time=i,priced_action=False)
        market=exposure(dict(domains=[dict(domain=r,market=True)for r in (1,2)],
                  messages=[row(1,1,10),row(2,1,12),row(3,2,2)],start_choice='x',end_gold=2,healing=0))
        self.assertEqual(market['spending'],0);self.assertEqual(market['affordable'],1)
if __name__=='__main__':unittest.main()
