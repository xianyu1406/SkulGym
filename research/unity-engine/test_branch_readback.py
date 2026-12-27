import unittest
from branch_readback import project_save,compare_start
class StartProjection(unittest.TestCase):
    def test_warm_stop_and_readback_are_distinct(self):
        file=dict(health=85,first='one',second='two',gold=74,bones=7,mirrorWins=2,witch=[0]*12,
                  selectedMirror=4,pathIndex=1,stageIndex=0)
        visible=dict(project_save(file),hp=70,skull='two',nextSkull='one')
        self.assertEqual(set(compare_start(file,visible)),{'hp','skull','nextSkull'})
        self.assertEqual(compare_start(file,project_save(file)),{})
        self.assertEqual(set(compare_start(file,dict(project_save(file),traits=[1]*12))),{'traits'})
    def test_missing_data_is_not_a_match(self):
        with self.assertRaises(KeyError):project_save({})
if __name__=='__main__':unittest.main()
