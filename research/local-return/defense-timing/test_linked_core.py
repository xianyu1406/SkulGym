"""Exhaust all observations and counterfactual times in small worlds."""
import unittest, itertools, math, random
import numpy as np
from linked_core import aggregate, bounds, summarize, windows, contrasts, Windows

def literal(scope,live,terminal,hit,change,ticks,h):
    labels=[];first=[];tail=[]
    for t in ticks:
        y=-1
        for k in range(t+1,t+h+1):
            if k>=len(scope) or scope[k]!=scope[t]:break
            if hit[k] and (live[k] or terminal[k]):
                y=1
                break
            if not live[k]:break
            if k==t+h:y=0
        affected=-1
        if y!=-1:
            for j in range(t,min(t+h,len(change))):
                if j>t and hit[j]:break
                if change[j]:
                    affected=j
                    break
        labels.append(y);first.append(affected)
        tail.append(t+h-affected if affected>=0 else 0)
    return labels,first,tail

def enumerated(w,p,q,cost,weights,h):
    known=[i for i,y in enumerate(w.label) if y>=0]
    ids=sorted(set(w.action)-{-1})
    def loss(u,y):
        return (u-y)**2 if cost=='brier' else -math.log(max(u if y else 1-u,1e-7))
    def evaluate(alt=None):
        return math.fsum(weights[i]*(loss(q[i],label)-loss(p[i],label)) for i in known
            for label in [int(w.label[i]) if alt is None or w.action[i]<0 else int(alt[w.action[i]]<=w.tail[i])])/sum(weights[i] for i in known)
    seen=evaluate()
    world=[(evaluate(dict(zip(ids,times))),times)for times in itertools.product(range(1,h+2),repeat=len(ids))]
    return seen,min(v for v,_ in world),max(v for v,_ in world)

class LinkedTests(unittest.TestCase):
    def simple(self,actions,events,h=3,stop=None,new=None):
        n=len(actions);terminal=[False]*(n+1);live=[True]*(n+1);scope=[0]*(n+1)
        if stop is not None:terminal[stop]=True;live[stop]=False
        if new is not None:scope[new:]=[1]*(n+1-new)
        return windows(scope,live,terminal,[j in events for j in range(n+1)],actions,np.flatnonzero(live[:-1]),h)
    def test_before_and_at_command(self):
        w=self.simple([0,1,0,0,0],[1,3])
        self.assertEqual(w.label.tolist(),[1,1,1,-1,-1])
        self.assertEqual(w.action.tolist(),[-1,1,-1,-1,-1])
        self.assertTrue(w.prior_event[0])
    def test_last_transition_is_affected(self):
        w=self.simple([0,0,1,0,0],[])
        self.assertEqual(w.tail[:3].tolist(),[1,2,3])
        self.assertEqual(w.label[-2:].tolist(),[-1,-1])
    def test_new_action_at_horizon_cannot_change_it(self):
        w=self.simple([0,0,0,1,0],[3])
        self.assertEqual(w.action[0],-1)
        self.assertEqual(w.label[0],1)
    def test_lethal_final_and_missing_edge(self):
        self.assertEqual(self.simple([1,0,0],[3],stop=3).label.tolist(),[1,1,1])
        self.assertEqual(self.simple([0,0,0],[],stop=3).label.tolist(),[-1,-1,-1])
        self.assertEqual(self.simple([0,0,0],[3],stop=3,new=3).label.tolist(),[-1,-1,-1])
        self.assertEqual(self.simple([0,0,0],[2],new=3).label.tolist(),[1,1,-1])
    def test_monotonicity_matters(self):
        # First changed input at 1. Remaining times 1 and 2. Label pair (1,0) is impossible.
        w=self.simple([0,1,0],[],h=2)
        a,b=summarize(w,[.2,.8,.9],[.8,.2,.8],'brier')
        r=bounds(a,b)
        self.assertAlmostEqual(r['linked_low'],0)
        self.assertAlmostEqual(r['free_low'],-.6)
        self.assertAlmostEqual(r['linked_high'],.6)
        self.assertAlmostEqual(r['free_high'],.6)
        self.assertEqual(aggregate([('a',a,b)],0)['min_groups'],0)
    def test_bruteforce_all_binary_histories(self):
        n=5;checked=0
        rows=list(itertools.product([0,1],repeat=n))
        for change in rows:
            for hp in rows:
                w=self.simple(change,[i+1 for i,v in enumerate(hp)if v],h=2)
                z=literal([0]*(n+1),[1]*(n+1),[0]*(n+1),[0,*hp],change,list(range(n)),2)
                self.assertEqual((w.label.tolist(),w.action.tolist(),w.tail.tolist()),z)
                p=[.05,.4,1.,0.,.037];q=[0.,.2,.85,1.,.709];weights=[1,2,3,4,5]
                for cost in ('brier','nll'):
                    r=bounds(*summarize(w,p,q,cost,weights))
                    direct=enumerated(w,p,q,cost,weights,2)
                    for exp,key in zip(direct,('observed_gap','linked_low','linked_high')):
                        self.assertAlmostEqual(exp,r[key],places=11)
                    checked+=1
        self.assertEqual(checked,2048)
    def test_random_break_and_hold(self):
        rng=random.Random(457)
        for _ in range(150):
            n=rng.randint(2,100);x=list(range(n+1))
            scope=[rng.randint(1,3)if j%11==0 else 1 for j in x]
            live=[rng.random()>.12 for j in x]
            terminal=[not v and rng.random()>.7 for v in live]
            hit=[False]+[rng.random()<.1 for j in range(n)]
            change=[rng.random()<.12 for j in range(n)]
            tick=np.array([j for j in range(n)if live[j]],dtype='i4')
            h=rng.randint(1,18);p=[rng.random()for j in tick];q=[rng.random()for j in tick]
            w=windows(scope,live,terminal,hit,change,tick,h)
            z=literal(scope,live,terminal,hit,change,tick,h)
            self.assertEqual((w.label.tolist(),w.action.tolist(),w.tail.tolist()),z)
            a,b=summarize(w,p,q,'brier');c,d=summarize(w,q,p,'brier')
            r=bounds(a,b);s=bounds(c,d)
            if a['observed']:
                self.assertAlmostEqual(r['linked_low'],-s['linked_high'])
                self.assertAlmostEqual(r['free_high'],-s['free_low'])
    def test_weighted_reversal(self):
        w=self.simple([1,1,1,1],[],h=1)
        a,b=summarize(w,[.5]*4,[0]*4,'brier',[1,1,1,1])
        self.assertEqual(aggregate([('v',a,b)],0)['min_groups'],1)
        u=self.simple([1,1,1,1],[],h=1)
        a,b=summarize(u,[.75]*4,[.25]*4,'brier')
        s=aggregate([('A',a,b),('B',a,b)],100)
        self.assertEqual(s['min_groups'],4)
        self.assertEqual(s['forced'],'unidentified')
        self.assertEqual(s['means']['linked_low'],-.5)
        self.assertEqual(s['means']['linked_high'],.5)
    def test_fixed_excluded_and_no_scores(self):
        fixed=self.simple([0,0,0],[],h=1)
        a,b=summarize(fixed,[.7]*3,[.4]*3,'brier')
        self.assertEqual(aggregate([('v',a,b)])['forced'],'alternative')
        self.assertIsNone(aggregate([('v',a,b)])['min_groups'])
        c,d=summarize(self.simple([0],[],h=3),[.8],[.6],'brier')
        self.assertEqual(aggregate([('c',c,d)])['forced'],'unobserved')
        self.assertEqual(aggregate([('c',c,d)])['forced_all'],'unidentified')
        z=windows([0],[0],[0],[0],np.zeros(0),np.array([],dtype='i4'),3)
        e,f=summarize(z,[],[],'brier')
        self.assertEqual(aggregate([('x',e,f)])['empty'],['x'])
    def test_bad_inputs(self):
        w=self.simple([0,1,0],[],h=2)
        for p in ([1.,float('nan'),0.],[-1,0,0],[.1]):
            with self.assertRaises(ValueError):summarize(w,p,[0,0,0],'nll')
        with self.assertRaises(ValueError):summarize(w,[0,0,0],[1,1,1],'nll',[1,0,1])
        with self.assertRaises(ValueError):windows([0],[1],[1],[0],[],np.array([],dtype=int),9)
        reversed_y=Windows(w.tick,np.array([1,0,-1]),w.action,w.tail,w.prior_event)
        with self.assertRaises(ValueError):summarize(reversed_y,[0,0,0],[1,1,1],'brier')
        x=summarize(w,[0,0,0],[1,1,1],'brier')
        with self.assertRaises(ValueError):aggregate([('x',*x),('x',*x)])
        with self.assertRaises(ValueError):windows([0,0],[1,1],[0,0],[0,0],[1],[0,0],1)
        with self.assertRaises(ValueError):contrasts(['x'],[0],'brier')

if __name__=='__main__':unittest.main()
