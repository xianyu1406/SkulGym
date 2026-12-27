import unittest,math
from retry_regret import tradeoff,probability,cases,policies
from redirect_costs import Redirect,INF
class Tradeoff(unittest.TestCase):
    def test_minimax(self):
        for b in range(21):
            for c in range(21):
                def value(p):return max((1-p)*b,p*c)
                optimum=probability(b,c)
                self.assertLessEqual(value(optimum),min(value(j/128)for j in range(129))+1.e-12)
                self.assertEqual(value(int(b>c)),min(b,c))
    def test_example(self):
        q=Redirect(0,3,1,2,2,1,1,6,7)
        self.assertEqual(tradeoff(q,16),(4,2))
        self.assertEqual(cases(q,"once",16,[True,False]),(8,4))
        self.assertEqual(cases(q,"persistent",16,[True,True]*8),(8,10))
        self.assertEqual(cases(q,"persistent",7,[True]*7),(8,8))
        self.assertEqual(policies(q,16)["discrete"],1)
        self.assertEqual(tradeoff(q,4),(1,0))
    def test_no_exit(self):
        q=Redirect(0,3,1,2,2,1,1,INF,INF)
        self.assertIsNone(tradeoff(q,16))
        self.assertEqual(cases(q,"persistent",7,[True]*8),(8,8))
        self.assertEqual(cases(q,"once",7,[True,False]),(4,4))
if __name__=="__main__":unittest.main()
