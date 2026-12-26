import copy,json,unittest
from evidence_report import HERE,render,compile_data
from actor_partition import load
from equivalent_visits import verify
class DashboardEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=HERE/'matched-results'
        cls.data,cls.paths=compile_data(cls.source)
    def read(self,name):return json.loads((self.source/(name+'.json')).read_bytes())
    def test_capacity_recommendations(self):
        for category in ('engine','actor'):
            for case in ('tree','hero'):
                m=self.data[category][case]
                self.assertEqual(len(m['rows']),8)
                for goal,levels in m['decisions'].items():
                    for n,target in enumerate(levels,1):
                        key='active_hz' if goal=='throughput' else 'cold_hz'
                        self.assertTrue(1<=target<=n)
                        self.assertGreaterEqual(m['rows'][target-1][key],.97*max(o[key]for o in m['rows'][:n]))
        self.assertEqual(self.data['work']['frames'],1296000)
        self.assertEqual(self.data['boundary']['9']['clients'],18)
    def test_shipped_offline(self):
        html=render(self.data)
        self.assertIn('自主决策',html)
        self.assertIn('进入第一章',html)
        self.assertIn('场景查找',html)
        for term in ('PILOT_LOG','http:','https:','src=','@@','Skul.exe','<iframe','fetch('):
            self.assertNotIn(term,html)
        self.assertGreaterEqual(len(self.paths),17)
        self.assertEqual(self.data['rejected']['status'],'rejected')
        self.assertEqual(self.data['rejected']['clues'],5)
        self.assertEqual(self.data['rejected']['story_added'],1)
        data=copy.deepcopy(self.data);data['campaigns'][0]['start']='</script>'
        with self.assertRaises(ValueError):render(data)
    def test_progress_accounting(self):
        attempt=self.data['costs']
        self.assertEqual(attempt['clients'],2*attempt['attempts']+len(attempt['chains']))
        self.assertEqual({s['start']for s in attempt['chains']},{'blank','resume','proof'})
        self.assertTrue(any(u['terminal']=='death'for r in self.data['campaigns']for u in r['attempts']))
        self.assertEqual(self.data['pickup']['change']['chapter'],-5180)
        self.assertEqual(self.data['pickup']['arms']['a']['acquisition'],[0,0])
        self.assertEqual(self.data['pickup']['arms']['b']['acquisition'],[2,2])
    def test_reject_changed_membership(self):
        x=self.read('actor-stages27');z=self.read('actor-scale27')
        load(x,z)
        x['rows'][0]['all']['read']+=1
        with self.assertRaises(ValueError):load(x,z)
        from rejected_checkpoint import compute
        example=self.read('castle-rejected27')
        example['not_promoted']=False
        with self.assertRaises(ValueError):compute(example)
        x=self.read('approach27')
        x['runs'][1]['targets'][0]['retained']=False
        with self.assertRaises(ValueError):verify(x)
    def test_cost_ledger(self):
        for chain in self.data['timing'].values():
            for row in chain.values():
                self.assertTrue(0<row['observation']+row['plan']<=1)
                self.assertTrue(row['slow']>=.01*row['count'])
if __name__=='__main__':unittest.main()
