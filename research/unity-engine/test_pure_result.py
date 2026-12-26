import io,contextlib,json,unittest,copy
from pathlib import Path
from pure_result import audit,pair

class Records(unittest.TestCase):
    def setUp(self):
        self.p=Path(__file__).parent/'matched-results/no-planner26.json'
        self.g=json.loads(self.p.read_bytes())['panels'][0]
    def test_unchanged(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audit(self.p),144000)
    def test_no_planner(self):
        for k,v in [('decision',[0,1,0]),('callbacks',1),('cold_s',0)]:
            g=copy.deepcopy(self.g);g['runs'][1][k]=v
            with self.assertRaises(ValueError):pair(g)
        g=copy.deepcopy(self.g);g['runs'][2]['input']='unmatched'
        self.assertIsNone(pair(g)['gain'])
    def test_different(self):
        for k,v in [('role','auto'),('no_proposal',False),('safe',False),('steps',0)]:
            g=copy.deepcopy(self.g);g['runs'][0][k]=v
            self.assertFalse(pair(g)['comparable'])
        self.g['pairs'][1][4]=1
        self.assertIsNone(pair(self.g)['wall_reduction'])
    def test_crossover(self):
        self.g['runs'].reverse()
        self.g['runs'][0]['group']=1
        with self.assertRaises(ValueError):pair(self.g)

if __name__=='__main__':unittest.main()
