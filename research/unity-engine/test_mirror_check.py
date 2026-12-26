from mirror_check import classify
from unittest import TestCase

class MirrorCredit(TestCase):
    def test_native_credit_is_not_a_label(self):
        a=dict(chapter='HardmodeCastle',clearedLevel=9,wins=10,rookie=False,difficulty=10,
             normalFlag=True,resultSource='',outcome='',frame=0)
        b=dict(a,frame=1000,clearedLevel=10,wins=11,resultSource='UI.GameResult.ShowEndingResult',outcome='victory',stop=False,bossKills=1)
        self.assertTrue(classify(a,b)['ending_observed'])
        for x in ({'wins':10},{'difficulty':9},{'rookie':True},{'clearedLevel':9},{'resultSource':''},{'outcome':'death'},{'stop':True}):
            self.assertFalse(classify(a,dict(b,**x))['ending_observed'])
