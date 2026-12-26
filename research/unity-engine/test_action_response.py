from unittest import TestCase
from action_response import intervals,classify,panel

class Horizon(TestCase):
    def test_tie_and_tradeoff_are_distinct(self):
        self.assertEqual(classify(0,0),'same')
        self.assertEqual(classify(3,-1),'less_harm_less_gross')
        self.assertEqual(classify(-3,1),'more_harm_more_gross')
        self.assertEqual(classify(0,1),'keep')
        self.assertEqual(classify(-1,0),'omit')
    def test_all_boundaries(self):
        self.assertEqual(intervals([True,True,None,False,True]),[[1,2,True],[3,3,None],[4,4,False],[5,5,True]])
        self.assertEqual(intervals([]),[])
    def test_sign(self):
        a={'series':{'hp':[0,-3],'taken':[0,3],'damage':[2,8]}}
        b={'series':{'hp':[0,-5],'taken':[0,5],'damage':[3,6]}}
        result=panel(a,b)
        self.assertEqual([q['after']for q in result],[1,2])
        self.assertEqual([q['status']for q in result],['omit','keep'])
        self.assertEqual((result[-1]['avoided'],result[-1]['gross']),(2,2))
if __name__=='__main__':__import__('unittest').main()
