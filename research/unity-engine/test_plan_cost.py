import unittest
from plan_cost import instrument,METHODS,names

class ProbeCoverage(unittest.TestCase):
    def test_transparent_call_and_exception_exit(self):
        code='    static int Price(int x,out int y,int limit=-1){y=x;return limit;}'
        inspected=instrument(code,'Price',7)
        self.assertIn('try{return ProfileBody7(x,out y,limit);}',inspected)
        self.assertIn('finally{PlanBudget.Finish(7,started);}',inspected)
        self.assertIn('static int ProfileBody7(int x,out int y,int limit=-1){y=x;return limit;}',inspected)
    def test_void_and_ambiguous(self):
        code='    static void Begin(){Reset();}'
        self.assertIn('try{ProfileBody1();}',instrument(code,'Begin',1))
        with self.assertRaises(RuntimeError):instrument(code+'\n'+code,'Begin',1)
    def test_unique(self):
        self.assertEqual(len(METHODS),len(set(names())))
        self.assertEqual(names()[0],'Strategy_PlanCore')
if __name__=='__main__':unittest.main()
