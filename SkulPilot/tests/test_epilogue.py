"""Mirror credit and native epilogue completion are distinct observations."""
import unittest
from dataclasses import replace
from test_mission import save
from pilot.mission import Step
from pilot.autoplay import mirror_receipt,verify_epilogue

class Epilogue(unittest.TestCase):
    def setUp(self):
        n=3
        self.start=save(n,True,continued=True,chapterIndex=14)
        self.entry=dict(frame=0,chapter='HardmodeChapter6',difficulty=n,wins=n+1,clearedLevel=n,
            resultSource='',emperorDefeatFrame=-1,emperorCleared=False)
        self.terminal=self.entry|dict(frame=101,resultSource='UI.GameResult.ShowEndingResult',
            outcome='victory',hp=1,emperorDefeatFrame=92,emperorCleared=True)
        self.live=self.start|dict(emperor=True)
        self.choice=Step(n,'emperor','current',1.)
        self.home=self.live|dict(continued=False)
    def record(self):
        return mirror_receipt(self.start,self.entry,self.terminal,self.live,self.choice)
    def test_no_extra_clear(self):
        r=self.record()
        self.assertEqual(r['basis'],'resumed_epilogue')
        self.assertEqual(r['before'],r['at_result'])
        verify_epilogue(r,self.home,self.home)
        self.terminal.update(resultSource='UI.EndingGameResult.Show')
        self.assertEqual(self.record(),r)
    def test_previous_king_alone_is_insufficient(self):
        self.start.update(emperor=True)
        self.entry.update(emperorCleared=True)
        self.assertEqual(self.record()['basis'],'resumed_epilogue')
        self.terminal.update(emperorDefeatFrame=-1)
        with self.assertRaises(RuntimeError):self.record()
    def test_zero_counter_cannot_qualify(self):
        for v in (self.start,self.live):v.update(mirrorWins=0)
        for v in (self.entry,self.terminal):v.update(wins=0)
        with self.assertRaises(RuntimeError):self.record()
    def test_wrong_origin(self):
        for key,diffs in {
           'start':[dict(continued=False),dict(mirrorMode=False),dict(normalEnding=False),dict(selectedMirror=1),
                    dict(highestMirror=2),dict(mirrorWins=5),dict(mirrorWins=0)],
           'entry':[dict(frame=2),dict(chapter='HardmodeChapter5'),dict(difficulty=2),dict(emperorCleared=True),
                    dict(emperorDefeatFrame=0),dict(emperorDefeatFrame=2),dict(resultSource='old'),dict(wins=0)],
           'terminal':[dict(hp=0),dict(resultSource=''),dict(frame=0),dict(emperorDefeatFrame=102),dict(emperorDefeatFrame=0),
                    dict(difficulty=4),dict(emperorCleared=False),dict(outcome='stalled'),dict(clearedLevel=0),
                    dict(chapter='HardmodeChapter5'),dict(darkDefeatFrame=1,hiddenClear=3)],
           'live':[dict(emperor=False),dict(mirrorMode=False),dict(mirrorWins=3),dict(highestMirror=2),
                   dict(selectedMirror=1),dict(highestMirror=4)]}.items():
            old=getattr(self,key)
            for d in diffs:
                with self.subTest(key=key,d=d):
                    setattr(self,key,old|d)
                    with self.assertRaises(RuntimeError):self.record()
            setattr(self,key,old)
        for d in (dict(ending='dark'),dict(ending='secret'),dict(ending='mirror'),dict(intent='advance'),dict(difficulty=1)):
            with self.assertRaises(RuntimeError):
                mirror_receipt(self.start,self.entry,self.terminal,self.live,replace(self.choice,**d))
    def test_two_fresh_kills_required_for_joint_challenge(self):
        self.choice=replace(self.choice,ending='secret')
        self.terminal.update(hiddenClear=3,darkDefeatFrame=44)
        self.assertEqual(self.record()['basis'],'resumed_epilogue')
        self.terminal.update(darkDefeatFrame=96)
        with self.assertRaises(RuntimeError):self.record()
    def test_cold_and_hot_must_both_retain(self):
        for d in (dict(emperor=False),dict(continued=True),dict(normalEnding=False),dict(mirrorWins=1),
                  dict(mirrorWins=5),dict(highestMirror=1),dict(highestMirror=4)):
            for pair in ((self.home,self.home|d),(self.home|d,self.home)):
                with self.assertRaises(RuntimeError):verify_epilogue(self.record(),*pair)
        # Even a matching old pair must not hide loss of the new achievement.
        with self.assertRaises(RuntimeError):verify_epilogue(self.record(),self.home|dict(emperor=False),self.home|dict(emperor=False))
    def test_regular_mirror_requires_higher_counter(self):
        self.entry.update(chapter='HardmodeChapter4')
        self.choice=replace(self.choice,ending='mirror')
        self.terminal.update(emperorCleared=False,emperorDefeatFrame=-1,chapter='HardmodeChapter5')
        with self.assertRaises(RuntimeError):self.record()
        self.live.update(mirrorWins=5,emperor=False)
        self.assertEqual(self.record()['basis'],'new_mirror_credit')
        self.live.update(highestMirror=2)
        with self.assertRaises(RuntimeError):self.record()
