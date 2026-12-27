"""The game resets per-run state at the castle. Long-term planning uses durable data."""
import unittest
from test_mission import save
from pilot.autoplay import (World,Goal,plan,check_commit,verify_ending_record,
    verify_epilogue,mirror_receipt,assess_goal,objective_proof)
from pilot.mission import Step
class Story(unittest.TestCase):
    def setUp(self):
        self.active=save(3,True,continued=True,chapterIndex=14,emperorEnding=False)
        self.ending=self.active|dict(emperor=True)
        self.home=self.active|dict(continued=False,emperorEnding=True)
        self.goal=Goal(emperor=True)
        self.decision=plan(World.observe(self.active),self.goal)
    def test_old_history_is_not_required(self):
        self.assertFalse(World.observe(self.ending).emperor)
        self.assertTrue(World.observe(self.home).emperor)
        self.assertEqual(plan(World.observe(self.home),self.goal).action,'done')
        self.assertFalse(plan(World.observe(self.home|dict(emperorEnding=False)),self.goal).goal_met)
        self.assertEqual(plan(World.observe(self.home),Goal(challenge=3,emperor=True)).next.ending,'emperor')
        self.assertTrue(World.observe(save(3,True,emperor=True)).emperor)
    def test_both_columns_are_checked(self):
        expected=check_commit(self.active,self.home,self.home,self.decision,self.goal,True)
        self.assertEqual(expected,{})
        for bad in [self.home|dict(emperorEnding=False),self.home|dict(emperor=True),save(3,True,emperor=True)]:
            with self.assertRaises(RuntimeError):check_commit(self.active,bad,self.home,self.decision,self.goal,True)
        with self.assertRaises(RuntimeError):
            check_commit(self.home,self.home|dict(emperorEnding=False),self.home|dict(emperorEnding=False),self.decision,self.goal,True)
        for bad in (dict(emperor=1),dict(emperorEnding=1),dict(emperorEnding=None)):
            with self.assertRaises(ValueError):World.observe(self.home|bad)
    def test_no_promotion_on_loss(self):
        event=dict(status='victory',encounter={'emperor':True})
        verify_ending_record(event,self.home,self.home)
        for bad in (self.ending,save(3,True,emperor=True)):
            with self.assertRaises(RuntimeError):verify_ending_record(event,self.home,bad)
            with self.assertRaises(RuntimeError):verify_ending_record(event,bad,self.home)
        verify_ending_record(event|dict(status='death'),self.ending,self.ending)
    def test_again_needs_a_current_defeat(self):
        level=3;step=Step(level,'emperor','current',1.)
        begin=self.active|dict(emperorEnding=True)
        op=dict(frame=0,difficulty=level,wins=4,clearedLevel=level,chapter='HardmodeChapter6',
            resultSource='',emperorDefeatFrame=-1,emperorCleared=False)
        terminal=op|dict(frame=100,outcome='victory',hp=9,resultSource='UI.GameResult.ShowEndingResult',
               emperorDefeatFrame=42,emperorCleared=True)
        receipt=mirror_receipt(begin,op,terminal,self.ending|dict(emperorEnding=True),step)
        verify_epilogue(receipt,self.home,self.home)
        with self.assertRaises(RuntimeError):
            mirror_receipt(begin,op,terminal|dict(emperorDefeatFrame=-1),self.ending|dict(emperorEnding=True),step)
        challenge=Goal(challenge=level,emperor=True)
        episode=dict(arrived=True,status='victory',end=terminal,encounter=objective_proof(terminal,step,'victory'))
        self.assertTrue(assess_goal(World.observe(self.home),challenge,step,episode)['challenge']['confirmed'])
        self.assertFalse(assess_goal(World.observe(self.ending),challenge,step,episode)['challenge']['confirmed'])
        self.assertFalse(assess_goal(World.observe(self.home),challenge)['goal_met'])
