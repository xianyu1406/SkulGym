import unittest
import numpy as np
import struct
from motor_signals import decode,tabulate,trials,predict,by_group
def actors():
    m={k:np.zeros(22)for k in 'tick unity bind hp room roomAfter skull pressed held requested sampled scale x y taken blocked dialogue interacting why enemyCount'.split()}
    m['tick']=np.arange(22);m['bind'][:]=m['unity'][:]=m['tick']+11
    m['scale'][:]=m['hp'][:]=1;m['sampled'][:]=2**18-1
    for k in ('held','pressed','requested'):
        m[k][1]=1;m[k][3]=34
    m['x'][5:]=-.75
    b=b''.join(struct.pack('<4if2i',i,i+11,1,-1,0.,(8 if i==3 else 272 if i==4 else 0),2)for i in range(22))
    a=decode(b+struct.pack('<i',22),m)
    return m,a
class Gesture(unittest.TestCase):
    def test_temporal(self):
        m,a=actors();x=list(trials(m,a,{0:'x'},6))
        self.assertEqual(len(x),1)
        self.assertEqual(x[0]['pred'],dict(facing=1,desired=-1,current=1,previous=1,recent=-1,motion=1))
        self.assertEqual(x[0]['result'],-1)
        self.assertEqual(by_group(x)['action']['air_attack']['paired']['desired_facing']['left'],1)
        self.assertEqual(tabulate(x)['opposite'],1)
        m['requested'][9]=m['held'][9]=1
        self.assertEqual(next(trials(m,a,{0:'x'},6)),x[0])
        m['taken'][9]=1
        self.assertEqual(next(trials(m,a,{0:'x'},6))['rejected'],['harm'])
    def test_exclusions(self):
        m,a=actors();b=a.copy();b['state'][4]=0
        m['room'][2]=5
        self.assertEqual(next(trials(m,a,{0:'x'},6))['pred']['recent'],1)
        m['held'][6]=m['requested'][6]=1
        v=next(trials(m,b,{0:'x'},6))
        self.assertCountEqual(v['rejected'],['no_evading','no_running','reversed_later'])
    def test_ties(self):
        self.assertEqual(predict(-1,1,1,0,0,.05)['motion'],1)
        self.assertEqual(tabulate([])['valid'],0)
        with self.assertRaises(ValueError):decode(struct.pack('<i',-1),{})
