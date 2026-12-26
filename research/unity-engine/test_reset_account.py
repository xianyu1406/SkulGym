import unittest
from reset_account import validate,compare_arms, ARMS

def one(mode,serial=1):
    n,t={'passive':(3000,1800),'paced':(100,1850),'simulation':(120,360)}[mode]
    v=n/60 if mode=='simulation'else t/1000
    return dict(mode=mode,first=100,last=100+n,frequency=1000,elapsed=t,spent=1500 if mode=='paced'else 0,
      late=0,visits=n,skips=0,nativeSteps=20,time0=1.,time1=1.6,fixed0=1.,fixed1=1.5,
      realReads=20 if mode=='simulation'else 0,unscaledReads=0,dtReads=0,
      handoffReal=1+v,initialReal=1.,handoffUnscaled=1+v,initialUnscaled=1.)

def group():
    values=[]
    for j,m in enumerate((*ARMS,*reversed(ARMS))):
        r=one(m)
        values.append(dict(sample=str(j),mode=m,reading=r,reset_updates=r['visits'],complete=True,profile=True,guard=True))
    return values

class TestEntryClock(unittest.TestCase):
    def test_contrast(self):
        v=compare_arms(group())
        self.assertTrue(v['extension_gate'])
        self.assertAlmostEqual(.2,v['actual_reset_time_ratio'])
        self.assertAlmostEqual(1-20/2900,v['gap_reduction'])
    def test_no_false_admission(self):
        for k in ('complete','profile','guard'):
            a=group();a[0][k]=False
            self.assertFalse(compare_arms(a)['extension_gate'])
        a=group();a[2]['reading']['elapsed']=1920
        self.assertTrue(compare_arms(a)['extension_gate'])
        a[3]['reading']['elapsed']=1920
        self.assertFalse(compare_arms(a)['extension_gate'])
    def test_integrity(self):
        for k,v in [('skips',1),('handoffReal',0.),('spent',.1),('elapsed',float('nan')),('visits',2)]:
            with self.assertRaises(ValueError):validate(dict(one('simulation'),**{k:v}))
        a=group();a[0]['sample']=a[3]['sample']
        with self.assertRaises(ValueError):compare_arms(a)
        with self.assertRaises(ValueError):compare_arms(group()[:-1])
