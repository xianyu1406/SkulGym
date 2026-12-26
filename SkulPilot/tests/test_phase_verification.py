from test_mission import save,Goal,World,plan
from pilot.autoplay import check_commit,verify_handoff
from pilot.phase_verification import conditional,same_phase
from unittest.mock import patch
from pathlib import Path
import tempfile,unittest,copy

class ConditionalTechnology(unittest.TestCase):
    def setUp(self):
        self.old=save(1,True)|dict(tech=['one','two'],activeTech=['one','two'],availableFlags=3,activeFlags=3)
        self.cold=save(2,True)|dict(tech=['one','two','three'],activeTech=['one','two','three'],availableFlags=7,activeFlags=7)
        self.hot=self.cold|dict(tech=['one','two','three','new'],availableFlags=15)
        self.goal=Goal(clear=2);self.decision=plan(World.observe(self.old),self.goal)
    def test_original_refusal_still_reproducible(self):
        self.assertTrue(conditional(self.old,self.hot,self.cold,True))
        with self.assertRaisesRegex(RuntimeError,'availableFlags'):
            check_commit(self.old,self.hot,self.cold,self.decision,self.goal,True)
    def test_no_mutation_and_no_unearned_technology(self):
        a,b,c=copy.deepcopy((self.old,self.hot,self.cold))
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp)
            with patch('pilot.phase_verification.verify_stage',return_value=(c,b,2410,'original')) as check:
                changes,note=verify_handoff(a,b,c,self.decision,self.goal,True,root/'copy',root)
            self.assertEqual(changes,{})
            self.assertEqual(check.call_count,1);self.assertTrue((root/'phase-check.json').exists())
            self.assertEqual((note['active'],note['disk_available'],note['castle_available']),(7,7,15))
            self.assertEqual(note['visible_only_in_castle'],['new'])
            self.assertEqual((a,b,c),(self.old,self.hot,self.cold))
    def test_fresh_phase_must_match_every_field(self):
        for key,v in [('availableFlags',7),('activeFlags',15),('gold',10),('rescued',1),('selectedMirror',1),
              ('normalEnding',False),('witch',[1]*12),('unlocked',['other']),('tech',['one','two','three','four'])]:
            with self.assertRaises(RuntimeError):
                same_phase(self.old,self.hot,self.cold,self.cold,self.hot|{key:v},True)
            with self.assertRaises(RuntimeError):
                same_phase(self.old,self.hot,self.cold,self.cold|{key:v,'gold':10},self.hot,True)
    def test_reject_lost_metadata_and_unrelated_mismatch(self):
        cases=[self.hot|dict(gold=4),self.hot|dict(darkQuartz=1),self.hot|dict(activeFlags=15),
            self.hot|dict(tech=['one','two','two','new']),self.hot|dict(availableFlags=16),
            self.hot|dict(emperor=True),self.hot|dict(continued=True)]
        for view in cases:
            self.assertFalse(conditional(self.old,view,self.cold,True))
        self.assertFalse(conditional(self.old,self.cold,self.hot,True))
        self.assertFalse(conditional(self.hot,self.hot,self.cold,True))
        self.assertFalse(conditional(self.old,self.hot,self.cold,False))
        with patch('pilot.phase_verification.verify_stage') as fun:
            with self.assertRaises(RuntimeError):
                verify_handoff(self.old,self.hot|dict(activeFlags=15),self.cold,self.decision,self.goal,True,None,None)
            fun.assert_not_called()
    def test_default_does_not_add_a_process(self):
        with patch('pilot.phase_verification.verify_stage')as fun:
            self.assertEqual(verify_handoff(self.old,self.cold,self.cold,self.decision,self.goal,True,None,None),({},None))
            fun.assert_not_called()
if __name__=='__main__':unittest.main()
