"""Behavioral and consistency tests using aggregate game states; no personal data or episode rows."""
from pathlib import Path
import json,sys,random,itertools,unittest,dataclasses
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pilot.mission import Goal,World,Decision,InconsistentGoal,plan
from pilot.autoplay import preferences,level_budget
from pilot.config import CAPS
from pilot.invest import catalogue,total,legal
def save(mirror=-1,normal=False,tutorial=True,**extra):
    return dict(schema=1,tutorial=tutorial,continued=False,normalEnding=normal,highestMirror=mirror,mirrorWins=mirror+1,selectedMirror=max(0,mirror),
        mirrorMode=mirror>=0,rescued=0,witch=[0]*12,darkQuartz=0,unlocked=[],missing=['Item|O','Item|A','Weapon|P','Quintessence|I'],
        unavailable=['Item|X'],gold=0,bones=0,heartQuartz=0,first='',second='',essence='',availableFlags=0,activeFlags=0,hiddenLevel=-1,emperor=False,clues=0,health=0,chapterIndex=0,stageIndex=0,
        pathIndex=0,nodeIndex=0)|extra
def solve(x,**kw):return plan(World.observe(x),Goal(**kw))
class TestMission(unittest.TestCase):
    def test_first(self):
        self.assertEqual(solve(save(tutorial=False),clear=10).next.intent,'tutorial')
        self.assertEqual(solve(save(tutorial=True),clear=10).next.difficulty,-1)
    def test_unknown_history(self):
        x=save(3,True,continued=True,chapterIndex=10,selectedMirror=4,pathIndex=2)
        for goal in (dict(clear=10),dict(equipment='collect'),dict(emperor=True)):
            expected=solve(x,**goal)
            self.assertEqual(expected.action,'resume')
            self.assertEqual(expected.next.difficulty,4)
            for junk in (None,dict(episodes=999,levels=[10]*12),[],{'unreliable':True}):
                self.assertEqual(expected,solve(x|dict(previous=junk,development=junk,visits=junk),**goal))
    def test_direct(self):
        self.assertEqual(solve(save(9,True),clear=10).next.difficulty,10)
        self.assertEqual(solve(save(10,True),clear=10).action,'done')
        self.assertEqual(solve(save(10,True),challenge=10).action,'start')
        self.assertEqual(solve(save(6,True),challenge=9).action,'conflict')
        self.assertEqual(solve(save(6,True,continued=True),challenge=0).action,'conflict')
    def test_tasks(self):
        self.assertTrue(solve(save(4,True,emperor=True,hiddenLevel=2),emperor=True,dark=2).goal_met)
        self.assertEqual(solve(save(4,True,emperor=True,hiddenLevel=2),emperor=True,dark=4).next.ending,'dark')
        self.assertEqual(solve(save(3,True,rescued=7),clear=1,rescue=15).unresolved_allies,8)
        self.assertEqual(solve(save(3,True,rescued=7),clear=1,rescue=15).next.difficulty,-1)
        self.assertTrue(solve(save(3,True),clear=1,equipment='curated').goal_met)
        self.assertFalse(solve(save(3,True),clear=1,equipment='collect').goal_met)
    def test_equipment(self):
        basic=save(2,True)
        self.assertEqual(solve(basic,equipment='targets',targets=['P','Item|A']).missing,('Item|A','Weapon|P'))
        self.assertEqual(solve(basic,equipment='collect',exclude=['A']).missing,('Item|O','Quintessence|I','Weapon|P'))
        with self.assertRaises(InconsistentGoal):solve(basic,equipment='targets',targets=['X'])
        with self.assertRaises(InconsistentGoal):solve(basic,equipment='targets',targets=['P'],exclude=['Weapon|P'])
        with self.assertRaises(InconsistentGoal):solve(basic,equipment='targets',targets=['Unknown'])
        with self.assertRaises(InconsistentGoal):solve(basic|dict(witch=list(CAPS)),clear=10,witch_cap=[0]*12)
    def test_graph(self):
        cases=0
        for now,goal,dark,emperor in itertools.product(range(-2,11),range(-1,11),[None,0,5,10],[False,True]):
            x=save(max(-1,now),now>=-1)
            answer=solve(x,clear=goal,emperor=emperor,dark=dark)
            self.assertNotEqual(answer.action,'conflict')
            normal=x['normalEnding'];seen=x['highestMirror'];won=x['mirrorWins'];secret=-1;king=False
            for route in answer.route:
                tier=route.difficulty
                self.assertLessEqual(tier,min(10,seen+1)if normal else -1)
                if route.ending!='mirror':
                    self.assertGreaterEqual(won,2)
                    self.assertGreaterEqual(tier,0)
                    if route.ending in ('dark','secret'):secret=max(secret,tier)
                    if route.ending in ('secret','emperor'):king=True
                if tier==-1:normal=True
                else:seen=max(seen,tier);won+=1
            self.assertTrue(normal and seen>=goal)
            if dark is not None:self.assertGreaterEqual(secret,dark)
            if emperor:self.assertTrue(king)
            cases+=1
        print('Reachability checks',cases)
    def test_state_replan(self):
        start=save(1,True)
        before=solve(start,clear=9)
        updated=solve(start|dict(highestMirror=7,mirrorWins=9),clear=9)
        self.assertEqual(before.next.difficulty,2)
        self.assertEqual(updated.next.difficulty,8)
        self.assertEqual(solve(start,clear=9),before)
    def test_budget(self):
        goal=Goal(clear=10,equipment='collect')
        for q in (0,110,720,2000,5200,11000,90000):
            x=save(0,True,darkQuartz=q);s=World.observe(x)
            decision=plan(s,goal)
            cfg,estimate=preferences(x,goal,decision)
            lev=estimate['levels']
            self.assertTrue(legal(lev))
            self.assertLessEqual(estimate['quoted'],q)
            self.assertEqual(estimate['quoted'],total(catalogue()['costs'],lev))
            self.assertEqual(cfg['PILOT_DESTINATION'],'1')
            self.assertEqual(len(json.loads(cfg['PILOT_COLLECTION'])['visits']),0)
        x=save(2,True,darkQuartz=5000,continued=True);s=World.observe(x)
        self.assertEqual(level_budget(s,goal,plan(s,goal)),(s.witch,0))
if __name__=='__main__':unittest.main(argv=[sys.argv[0]],verbosity=2)
