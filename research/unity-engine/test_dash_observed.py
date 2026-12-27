import unittest
import numpy as np
from dash_observed import horizontal,events,summarize

def trajectory():
    keys='requested held pressed scale hp hasDash blocked dialogue interacting sampled bind unity footX room roomAfter skull taken dashCd enemyCount fixed why'.split()
    m={k:np.zeros(23) for k in keys}
    for k in ('scale','hp','hasDash','enemyCount'):m[k][:]=1
    m['sampled'][:]=(1<<18)-1
    m['fixed'][:]=np.arange(23)
    for k in ('requested','held','pressed'):
        m[k][0]=2
        m[k][3]=33
    m['footX'][9]=.25
    return m

class Direction(unittest.TestCase):
    def one(self,m,h=6):return list(events(m,{0:'x'},h))[0]
    def test_bits(self):
        self.assertEqual([horizontal(i)for i in range(4)],[0,-1,1,0])
    def test_time(self):
        m=trajectory();q=self.one(m)
        self.assertEqual((q['prior'],q['result'],q['clean'],q['fixed']),('reverse','against',True,6))
        m['requested'][9]=2
        m['pressed'][9]=32
        self.assertTrue(self.one(m)['clean'])
        m['requested'][8]=2
        self.assertFalse(self.one(m)['clean'])
        m['footX'][9]=-.25
        self.assertEqual(self.one(m)['result'],'along')
        m['footX'][9]=-.24999
        self.assertEqual(self.one(m)['result'],'small')
    def test_between(self):
        m=trajectory()
        m['taken'][7:]=2
        m['dashCd'][5:]=.95
        q=self.one(m)
        self.assertTrue(q['hurt'] and q['raised'] and not q['clean'])
        m['roomAfter'][8]=1
        m['pressed'][4]=512
        m['blocked'][9]=1
        m['skull'][7]=1
        self.assertCountEqual(self.one(m)['excluded'],['room','swap','control','skull'])
        self.assertEqual(self.one(m,20)['excluded'],['no_end'])
    def test_counts(self):
        m=trajectory();m['pressed'][22]=32
        sample=list(events(m,{0:'x'},6));r=summarize(sample)
        self.assertEqual((r['n'],r['excluded']['any'],r['table']['combat/clean/reverse']['against']),(2,1,1))
        m['requested'][0]=0
        self.assertEqual(self.one(m)['prior'],'none')
