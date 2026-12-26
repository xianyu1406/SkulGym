"""End-to-end goal reporting with synthetic reloaded views, no personal save or game."""
from pathlib import Path
import sys,io,tempfile,json,unittest,contextlib,itertools
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_mission import save
from pilot import autoplay as play
from pilot.mission import Goal,World,plan
from campaign_desk import describe

def episode(step,status='victory',**extra):
    end=dict(frame=120,difficulty=step.difficulty)|extra
    proof=play.objective_proof(end,step,status)
    return dict(status=status,end=end,arrived=True,encounter=proof,devices_observed=[],devices_unconfirmed=[])

class GoalReceipt(unittest.TestCase):
    def simulate(self,goal,start,final,status='victory',limit=1,inspect_only=False):
        def fake(folder,source,initial,current,decision,budget):
            q=folder/'native-slot'
            q.mkdir(parents=True)
            (q/'checkpoint.dat').write_bytes(b'synthetic opaque test fixture')
            return dict(episode(decision.next,status),world=final)
        with tempfile.TemporaryDirectory()as tmp:
            with patch.object(play,'inspect',side_effect=[start,final]),patch.object(play,'play',side_effect=fake)as call,contextlib.redirect_stdout(io.StringIO()):
                p=play.pursue(None,goal,limit=limit,max_ticks=160,folder=Path(tmp).resolve()/'scenario',observe_only=inspect_only)
                data=json.loads((p/'report.json').read_bytes())
            self.assertEqual(call.call_count,len(data['runs']))
            self.assertEqual((p/'latest.dat').exists(),bool(data['runs']))
            return data

    def test_combined_outcome(self):
        goal=Goal(clear=-1,challenge=-1,rescue=1,equipment='targets',targets=('Item|A',))
        for ally,gear in itertools.product((0,1),repeat=2):
            final=save(normal=True,rescued=ally)
            if gear:
                final['missing'].remove('Item|A')
                final['unlocked'].append('Item|A')
            data=self.simulate(goal,save(),final)
            with self.subTest(ally=ally,gear=gear):
                success=bool(ally and gear)
                self.assertEqual(data['game_status'],'victory')
                self.assertEqual(data['status'],'victory'if success else 'objective_missed')
                self.assertIs(data['goal_met'],success)
                self.assertIs(data['decision']['goal_met'],success)
                self.assertTrue(data['runs'][0]['verified'])
                self.assertEqual(data['runs'][0]['assessment'],data['assessment'])
                self.assertEqual(data['decision']['missing'],[]if gear else ['Item|A'])
                self.assertEqual(data['decision']['unresolved_allies'],0 if ally else 1)
                self.assertIsNone(data['decision']['next'])
                report=describe(final,data['decision'],data,None)
                self.assertIn('本局通关',report)
                if success:self.assertIn('目标均已核实',report)
                else:self.assertIn('待完成',report)

    def test_import_does_not_prove_new_challenge(self):
        goal=Goal(challenge=7,dark=6,emperor=True)
        state=World.observe(save(10,True,emperor=True,hiddenLevel=10))
        step=plan(state,goal).next
        self.assertEqual(step.ending,'secret')
        self.assertFalse(play.assess_goal(state,goal)['goal_met'])
        for win in (episode(step),episode(step,darkDefeatFrame=80,emperorDefeatFrame=70,hiddenClear=10,emperorCleared=True),
                    episode(step,difficulty=8,darkDefeatFrame=40,emperorDefeatFrame=70,hiddenClear=10,emperorCleared=True)):
            self.assertFalse(play.assess_goal(state,goal,step,win)['goal_met'])
        won=episode(step,darkDefeatFrame=40,emperorDefeatFrame=70,hiddenClear=10,emperorCleared=True)
        self.assertTrue(play.assess_goal(state,goal,step,won)['goal_met'])
        self.assertFalse(play.assess_goal(state,goal,step,won|{'arrived':False})['goal_met'])
        self.assertFalse(play.assess_goal(state,goal,step,won|{'encounter':{}})['goal_met'])
        old=won.copy()
        old.pop('encounter')
        self.assertFalse(play.assess_goal(state,goal,step,old)['goal_met'])

    def test_no_automatic_win_from_progress(self):
        world=save(10,True,hiddenLevel=10,emperor=True,rescued=15)
        for terminal in ('death','stalled','paused'):
            v=self.simulate(Goal(challenge=10),world,world,terminal)
            self.assertEqual(v['status'],terminal)
            self.assertFalse(v['goal_met'])
        view=self.simulate(Goal(challenge=10),world,world,inspect_only=True)
        self.assertIsNone(view['game_status'])
        self.assertFalse(view['goal_met'])
        done=self.simulate(Goal(clear=10),world,world)
        self.assertTrue(done['goal_met'])
        self.assertFalse(done['runs'])

    def test_ongoing_mission(self):
        x=self.simulate(Goal(clear=-1,rescue=3),save(),save(normal=True,rescued=1))
        self.assertEqual(x['status'],'paused')
        self.assertEqual(x['game_status'],'victory')
        self.assertEqual(x['assessment']['remaining'],['rescue'])
        self.assertEqual(x['decision']['unresolved_allies'],2)
        self.assertEqual(x['decision']['next']['intent'],'rescue')
        self.assertTrue(self.simulate(Goal(clear=-1,rescue=3),save(),save(normal=True,rescued=3))['goal_met'])

    def test_challenge_requires_saved_credit(self):
        start=save()
        v=self.simulate(Goal(challenge=-1),start,start)
        self.assertFalse(v['assessment']['challenge']['confirmed'])
        self.assertEqual(v['status'],'objective_missed')
    def test_dark_only_not_full_game(self):
        w=World.observe(save(5,True,hiddenLevel=4))
        goal=Goal(challenge=4,dark=4)
        step=plan(w,goal).next
        outcome=episode(step,'dark_cleared',darkDefeatFrame=90,hiddenClear=4)
        check=play.assess_goal(w,goal,step,outcome)
        self.assertEqual(play.challenge_result(outcome,check)[0],'dark_cleared')
        self.assertTrue(check['goal_met'])
        self.assertFalse(play.assess_goal(w,Goal(challenge=4,dark=4,rescue=15),step,outcome)['goal_met'])
if __name__=='__main__':unittest.main()
