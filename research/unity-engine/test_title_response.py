"""Tests for the decision to extend. Includes negative and interrupted observations."""
import unittest
from title_response import score,TARGETS,PILOT

def evidence():
    at={'early':2,'center':3,'late':4}
    return [dict(n=7200,case=20,arm=arm,target=TARGETS.get(arm),error=0. if arm in at else None,
                 trigger=at.get(arm,5),on_schedule=True,miss64=0,miss32=0)for arm in PILOT]

class TestTitle(unittest.TestCase):
    def test_support(self):
        q=score(evidence(),[],True)
        self.assertTrue(q['ready_for_extension'])
        self.assertEqual(71990,q['diagnostics']['covered'])
        self.assertEqual(6,q['diagnostics']['on_target'])
        self.assertFalse(score(evidence(),[],False)['ready_for_extension'])
    def test_ineligible(self):
        for k,v in [('on_schedule',False),('trigger',5),('error',.05),('error',None),('miss64',1),('miss32',None)]:
            a=evidence()
            a[1][k]=v
            with self.subTest(key=k,value=v):
                self.assertFalse(score(a,[],True)['ready_for_extension'])
        self.assertFalse(score(evidence()[1:],[],True)['ready_for_extension'])
    def test_different_phenomena(self):
        pair=dict(arms=['center','center'],common=500,common_schedule=312,physics_changes=2,
                  step_differences_matched_schedule=0,projection=dict(equivalent=False,other={'inputRepeat':1}))
        q=score(evidence(),[pair],True)['diagnostics']['pairs']['center']
        self.assertEqual(1,q['physics_diff'])
        self.assertEqual(0,q['physics_diff_same_clock_prefix'])
        self.assertEqual(0,q['core_matches'])
        self.assertEqual(1,q['repeat_diff'])
