from session_contract import Window,boundaries,Buttons,audit_buttons
import unittest
from dataclasses import replace
import math

class Session(unittest.TestCase):
    def test_cross_session_clocks(self):
        first=Window(5.,12.,5.,110.)
        later=Window(13.,20.,13.,118.)
        fixed=Window(13.,20.,111.,216.)
        self.assertTrue(next(boundaries([first,later]))['backwards'])
        self.assertEqual(first.continuation(13.),111.)
        self.assertTrue(next(boundaries([first,fixed]))['continuous'])
        self.assertFalse(next(boundaries([first,replace(later,local_start=109.)],3.))['continuous'])
        self.assertFalse(next(boundaries([first,replace(fixed,local_start=120.)]))['continuous'])
    def test_no_changing_source(self):
        v=Window(1,2,3,4)
        for n in [0,math.nan,math.inf]:
            with self.assertRaises(ValueError):v.continuation(n)
        with self.assertRaises(ValueError):Window(2,1,0,1)
        with self.assertRaises(ValueError):list(boundaries([v],-1.))
    def test_commit_and_clear(self):
        r=Buttons(0,2,2,0,0,7,cleared=7,before=0,last=2)
        x=audit_buttons([r],7,1)
        self.assertFalse(x['adjacent_ok'])
        self.assertTrue(x['native_history_ok'])
        self.assertEqual(x['counts']['explained_by_clear'],1)
        for k,value in [('cleared',None),('before',None),('last',None),('before',1),('cleared',0),('last',0),
                        ('up',1),('duplicate',1),('desired',0),('sampled',6)]:
            bad=audit_buttons([replace(r,**{k:value})],7,1)
            self.assertFalse(bad['native_history_ok'])
            self.assertNotIn('explained_by_clear',bad['counts'])
    def test_unknown_and_invalid(self):
        r=Buttons(0,1,1,1,0,3)
        x=audit_buttons([r],3,0)
        self.assertTrue(x['adjacent_ok'])
        self.assertFalse(x['native_history_ok'])
        for rows in ([],[r,r],[replace(r,held=4)],[replace(r,down=-1)],[replace(r,desired=True)]):
            with self.assertRaises(ValueError):audit_buttons(rows,3,0)
    def test_partial_mask(self):
        for previous in range(4):
            for fresh in range(4):
                for reset in range(4):
                    old=(previous&~reset)|(fresh&reset)
                    item=Buttons(0,fresh,fresh,fresh&~old,old&~fresh,3,cleared=reset,before=previous&~reset,last=old)
                    x=audit_buttons([item],3,previous)
                    self.assertTrue(x['native_history_ok'])
                    self.assertEqual(x['adjacent_ok'],not((previous^fresh)&reset))
