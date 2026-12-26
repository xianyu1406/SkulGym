import unittest
import numpy as np
from repeat_review import exclusively_repeat,predict
from repeat_study import orders,ARMS,measured
from press_contract import single
from repeat_contract import uniform_clock
from collections import Counter

class Sequence:
    def __init__(self):
        n=80
        self.fields={k:np.zeros(n)for k in ('inputLast','held','inputRepeat','repeatRead','repeatDuplicate','repeatMixed','repeatTime')}
        self.fields['held'][:]=1;self.fields['inputLast'][1:]=1;self.fields['repeatRead'][:]=1
        self.fields['repeatTime'][:]=[uniform_clock(2.,i,60,'last')for i in range(n)]
        for j in range(18):
            for name,d in (('deadline',0.),('initialDelay',.8),('nextDelay',.1)):
                self.fields[name+str(j)]=np.full(n,single(d))
        def apply(i,c,t,x):
            self.fields['deadline0'][i]=c.deadlines[1]
            self.fields['inputRepeat'][i]=x.predicted
        self.fields['inputTime']=np.arange(n)+197
        self.fields['repeatReadFrame']=self.fields['inputTime'].copy()
        self.fields['unityNext']=self.fields['inputTime']+1
        self.fields['repeatWriteFrame']=self.fields['unityNext'].copy()
        self.at=set(self.fields)
        predict(self,2.,details=apply)
    def __call__(self,k):return self.fields[k]
class Study(unittest.TestCase):
    def test_orders(self):
        sequence=orders(list(range(10)),[3,6])
        self.assertEqual(len(sequence),56)
        self.assertEqual(sequence,orders(list(reversed(range(10))),[6,3]))
        for i in range(10):
            b=[r for r in sequence if r[0]==i]
            self.assertEqual(b,b[::-1])
            for a in ARMS:
                v=Counter(y for k,y,z in b if z==a)
                self.assertEqual(v,{'idle':2,'ready':2,'before':2}if i in (3,6)else {'idle':2})
    def test_exclusions(self):
        def decide(first,after,issue='x/prefix'):
            case={'issues':[issue],'pairs':{},'runs':{'x':{'comparison':{'first_prior':first,'post':after,'n':60}}}}
            return exclusively_repeat(case,{'x':'before'})
        self.assertEqual(decide(None,{'inputRepeat':4,'mask':59}),'only_repeat')
        self.assertEqual(decide(0,{'inputRepeat':4}),'multiple_or_other')
        self.assertEqual(decide(None,{'inputRepeat':4,'mask':58}),'multiple_or_other')
        self.assertEqual(decide(None,{'inputRepeat':59}),'unresolved')
        self.assertEqual(decide(None,{'inputRepeat':4},'x/operation'),'not_comparable')
    def test_native_readback(self):
        a=Sequence();facts=measured(a,2.)
        self.assertFalse(any(facts['failures'].values()))
        self.assertTrue(facts['counts']['repeated'])
        self.assertEqual(facts['readings']['deadlines'],80)
        for field,reason in [('repeatTime','timing'),('inputRepeat','flags'),('deadline0','deadline'),('repeatRead','scope'),
                             ('repeatReadFrame','commit'),('repeatWriteFrame','write'),('initialDelay8','initial'),('nextDelay0','delay'),('repeatMixed','multiple_values')]:
            q=a(field)[7];a(field)[7]=q+1;self.assertEqual(measured(a,2.)['failures'][reason],1);a(field)[7]=q

if __name__=='__main__':unittest.main()
