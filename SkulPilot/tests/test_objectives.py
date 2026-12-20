from test_mission import save,solve,preferences,InconsistentGoal,World,Goal,plan,unittest,json
from pilot.career import packs

class TestStateBudget(unittest.TestCase):
    def settings(self,x,**kw):
        goal=Goal(**kw);decision=plan(World.observe(x),goal)
        settings,budget=preferences(x,goal,decision)
        return json.loads(settings['PILOT_COLLECTION']),settings,budget
    def test_exclude_entire_set(self):
        for key,group in packs()[1].items():
            x=save(8,True,missing=group+['Item|O'])
            self.assertEqual(solve(x,exclude=(group[1],),equipment='collect').missing,('Item|O',))
            with self.assertRaises(InconsistentGoal):solve(x,targets=(group[0],),equipment='targets')
            with self.assertRaises(InconsistentGoal):solve(x,targets=tuple(group),exclude=(group[2],),equipment='targets')
            v,env,_=self.settings(x,targets=tuple(group),equipment='targets')
            self.assertEqual(set(v['required']),set(group));self.assertNotIn(key.split('|')[-1],env['PILOT_AVOID_ALTARS'].split(','))
            x['missing']=group[1:]+['Item|O'];x['unlocked']=[group[0]]
            v,_,_=self.settings(x,targets=tuple(group[1:]),equipment='targets')
            self.assertEqual(set(v['required']),set(group[1:]))
    def test_no_log_dependency(self):
        x=save(3,True,darkQuartz=9000)
        a,b,c=self.settings(x,equipment='collect')
        self.assertTrue(a['fromState']and a['collectionOnly']);self.assertEqual((c['quoted'],a['reserve']),(0,0))
        self.assertEqual(a['remaining'],4)
        self.assertEqual((a,b,c),self.settings(x|dict(offers={'Item|O':160},rounds=888,income=1000000),equipment='collect'))
        self.assertEqual(a['names'],[]);self.assertEqual(a['visits'],[])
        d,e,f=self.settings(x,equipment='collect',clear=10)
        self.assertFalse(d['collectionOnly']);self.assertGreater(f['quoted'],0)
        self.assertLessEqual(f['quoted']+f['reserve'],x['darkQuartz'])
    def test_selected_boss(self):
        x=save(10,True,emperor=True,hiddenLevel=10)
        for dark,king,mode in [(None,False,'mirror'),(None,True,'emperor'),(5,True,'secret'),(5,False,'dark')]:
            d=solve(x,challenge=5,dark=dark,emperor=king)
            self.assertEqual((d.action,d.next.ending),('start',mode))
        self.assertEqual(solve(x,challenge=2,dark=3).action,'conflict')
        self.assertEqual(solve(save(0,True),challenge=1,dark=1).action,'conflict')
        self.assertEqual(solve(x,clear=9,dark=10,emperor=True).action,'done')
    def test_named_scarcity(self):
        x=save(5,True,darkQuartz=400)
        for emphasis in ('collection','balanced','time','survival'):
            a,_,c=self.settings(x,emphasis=emphasis,equipment='targets',targets=('Item|O',))
            self.assertEqual(a['required'],['Item|O']);self.assertTrue(a['collectionOnly'])
            self.assertEqual(c['remaining'],1)
        hold,env,c=self.settings(x,challenge=2,equipment='hold')
        self.assertEqual(env['PILOT_SKIP_GEAR'],'*')
        self.assertEqual(c['quoted'],0)

if __name__=='__main__':unittest.main(argv=['settlement'],verbosity=2)
