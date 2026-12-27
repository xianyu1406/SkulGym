import unittest, itertools, math
from redirect_costs import enumerate_cases,estimates,scenario,disturbances,INF

class SyntheticRedirects(unittest.TestCase):
    def setUp(self):
        self.edges=[[1,2,4],[3],[0],[],[5],[3]]
        self.q=next(c for c in enumerate_cases(self.edges)[1]if c.s==0 and c.g==3 and c.w==2)
    def test_local_disturbance(self):
        q=self.q
        self.assertEqual((q.d,q.after,q.back,q.bypass,q.escape),(2,1,1,3,4))
        self.assertEqual(estimates(q,0),2)
        self.assertAlmostEqual(estimates(q,.25),2+2/3)
        self.assertEqual(estimates(q,1),3)
        self.assertEqual(scenario(q,'nominal','once',[True,False],10),4)
        self.assertEqual(scenario(q,'avoid','once',[True],10),5)
        self.assertEqual(scenario(q,'nominal','persistent',[True]*10,10),11)
        self.assertEqual(scenario(q,'known','persistent',[True]*10,10),3)
    def test_fallback(self):
        q=next(c for c in enumerate_cases([[1,2],[3],[0],[]])[1]if c.s==0 and c.g==3)
        self.assertTrue(math.isinf(estimates(q,1)))
        self.assertEqual(scenario(q,'avoid','once',[True,False],10),4)
        self.assertEqual(scenario(q,'expected','once',[True,False],10),4)
        self.assertEqual(scenario(q,'expected','persistent',[True]*10,10),11)
    def test_good_exit_after_redirection(self):
        q=next(c for c in enumerate_cases([[1,2],[3],[0,4],[],[5],[3]])[1]if c.s==0 and c.g==3 and c.w==2)
        self.assertEqual(q.escape,3)
        self.assertEqual(scenario(q,'expected','once',[True],6),4)
        self.assertEqual(estimates(q,1),4)
    def test_stochastic_oracle_against_bellman(self):
        # Exhaust all directed loop-free four-vertex topologies in both
        # tie orders. Compare the formula to independent Bellman iteration.
        tested=0
        pairs=[(i,j)for i in range(4)for j in range(4)if i!=j]
        for mask in range(1<<len(pairs)):
            edges=[[]for j in range(4)]
            for i,(u,v) in enumerate(pairs):
                if mask>>i&1:edges[u].append(v)
            for reverse in (False,True):
                for q in enumerate_cases(edges,reverse)[1]:
                    if tested%23==0:
                        for p in (.25,.75):
                            values=[0.0]*4
                            for _ in range(330):
                                new=[]
                                for u,targets in enumerate(edges):
                                    if u==q.g:new.append(0.0);continue
                                    terms=[1+(p*values[q.w]+(1-p)*values[v] if (u,v)==(q.s,q.v) else values[v])for v in targets]
                                    new.append(min(terms,default=INF))
                                values=new
                            self.assertAlmostEqual(estimates(q,p),values[q.s],places=7)
                    tested+=1
        self.assertGreater(tested,1000)
    def test_paired_exposures(self):
        for c in ('p25','p75'):
            small=disturbances(c,8,'s');large=disturbances(c,30,'s')
            self.assertEqual(len(small),16);self.assertEqual(small,[x[:8]for x in large])
    def test_reverse_tie(self):
        edges=[[1,2,3],[4],[4],[0],[]]
        decisions=[next(q.v for q in enumerate_cases(edges,v)[1] if q.s==0 and q.g==4 and q.w==3)for v in [False,True]]
        self.assertEqual(decisions,[1,2])

if __name__=='__main__':unittest.main()
