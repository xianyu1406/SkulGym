"""Structural checks use no user save files or game processes."""
from test_mission import save,solve,Goal,World,preferences,plan,InconsistentGoal
from pilot.autoplay import objective_proof,device_order,check_commit,stop_on_dark
from pilot.options import TECH,allowed
from pilot.config import CAPS
from types import SimpleNamespace
import unittest

class TestExecution(unittest.TestCase):
    def test_devices(self):
        for level in range(-1,11):
            target=min(level+1,10)
            active=allowed(target,level)&0x555
            state=World.observe(save(level,True,availableFlags=allowed(target,level),activeFlags=active))
            step=SimpleNamespace(difficulty=target,ending='mirror')
            for cap in (CAPS,(0,)*12):
                goal=Goal(devices='all',witch_cap=cap)
                desired=device_order(state,goal,step)
                self.assertEqual(desired,tuple(k for i,(k,_,_)in enumerate(TECH)if not active&(1<<i)and (allowed(target,level)&(1<<i))))
            self.assertEqual(device_order(state,Goal(devices='keep'),step),())
            self.assertEqual(device_order(state,Goal(devices=()),step),())
            empty=World.observe(save(level,True,continued=True))
            self.assertEqual(device_order(empty,goal,step),())
        x=save(6,True,activeFlags=1,availableFlags=255)
        goal=Goal.parse(dict(challenge=4,devices=['OmenAmplifier','SkullManufacturingMachine','GoldenCalculator']))
        cfg,budget=preferences(x,goal,plan(World.observe(x),goal))
        self.assertEqual(cfg['PILOT_DEVICE_NAMES'],'OmenAmplifier')
        self.assertEqual(budget['requested_devices'],('OmenAmplifier',))
        with self.assertRaises(InconsistentGoal):Goal.parse({'devices':['not-known']})
        with self.assertRaises(InconsistentGoal):Goal.parse({'devices':['OmenAmplifier']*2})
    def test_earned_in_this_game(self):
        x=dict(frame=1000,hiddenClear=10,emperorCleared=True)
        for want in ('dark','emperor','secret'):
            step=SimpleNamespace(difficulty=10,ending=want)
            status='dark_cleared'if want=='dark'else'victory'
            self.assertFalse(objective_proof(x,step,status)['confirmed'])
            real=x|dict(darkDefeatFrame=400 if want!='emperor'else -1,emperorDefeatFrame=900 if want!='dark'else -1)
            self.assertTrue(objective_proof(real,step,status)['confirmed'])
            self.assertFalse(objective_proof(real,step,'death')['confirmed'])
            if want=='secret':
                self.assertFalse(objective_proof(real|dict(emperorDefeatFrame=200),step,status)['confirmed'])
                self.assertFalse(objective_proof(real|dict(emperorDefeatFrame=1001),step,status)['confirmed'])
            self.assertEqual(stop_on_dark(Goal(challenge=10,dark=10),step),want=='dark')
    def test_progress_cannot_regress(self):
        for k,val in [('activeFlags',0),('availableFlags',0),('hiddenLevel',-1),('emperor',False),('mirrorWins',0),('rescued',0),('normalEnding',False)]:
            x=save(6,True,activeFlags=3,availableFlags=63,hiddenLevel=3,emperor=True,rescued=3)
            goal=Goal(clear=10);decision=plan(World.observe(x),goal)
            check_commit(x,x,x,decision,goal,True)
            with self.assertRaises(RuntimeError):check_commit(x,x|{k:val},x|{k:val},decision,goal,True)
    def test_paused_checkpoint(self):
        x=save(1,True,continued=True,gold=1228,darkQuartz=96)
        goal=Goal(clear=10);decision=plan(World.observe(x),goal)
        y=x|dict(gold=1113,darkQuartz=65)
        d=check_commit(x,x,y,decision,goal,False)
        self.assertEqual(d['gold']['save'],1113)
        self.assertEqual(d['darkQuartz']['live'],96)
        y=x|dict(continued=False)
        with self.assertRaises(RuntimeError):check_commit(x,y,y|dict(gold=800),decision,goal,True)
    def test_fixed_cap(self):
        x=save(5,True,darkQuartz=50000)
        goal=Goal(clear=10,buy_talents=False)
        env,quote=preferences(x,goal,plan(World.observe(x),goal))
        self.assertEqual(quote['quoted'],0)
        self.assertEqual(tuple(quote['levels']),(0,)*12)
        self.assertIn('HopeExtractor',env['PILOT_DEVICE_NAMES'])
    def test_menu_goals(self):
        x=save(10,True,hiddenLevel=10,emperor=True)
        for want,king in [(10,True),(None,True),(4,False)]:
            goal=Goal(challenge=10,dark=want,emperor=king)
            env,_=preferences(x,goal,plan(World.observe(x),goal))
            self.assertEqual(env['PILOT_ENDING'],'emperor')
            self.assertEqual(env['PILOT_DARK_ONLY'],'yes'if not king else'no')
            self.assertEqual(env['PILOT_RELIC'],'collect'if want is not None else'skip')

if __name__=='__main__':unittest.main()
