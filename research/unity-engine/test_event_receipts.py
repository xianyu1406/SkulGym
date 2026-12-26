from event_receipts import classify
from unittest import TestCase

class Terminal(TestCase):
    def test_no_goal_credit_from_budget_or_clock(self):
        a=dict(difficulty=-1,frame=0,chapter='Castle',rookie=False,normalFlag=False,playSeconds=0,outcome='',resultSource='')
        b=dict(a,chapter='Chapter5',normalFlag=True,outcome='victory',resultSource='UI.GameResult.ShowEndingResult',
            bossKills=1,frame=10,playSeconds=59,stop=False)
        self.assertEqual(classify(a,b),'observed ending')
        self.assertEqual(classify(a,dict(a,chapter='Chapter5',playSeconds=1000)),'not observed')
        for alt in [dict(rookie=True),dict(normalFlag=False),dict(stop=True),dict(resultSource=''),dict(outcome='death'),
            dict(playSeconds=0),dict(bossKills=0),dict(chapter='Chapter4'),dict(difficulty=0)]:
            self.assertEqual(classify(a,dict(b,**alt)),'needs review')
        self.assertEqual(classify(dict(a,normalFlag=True),b),'needs review')
