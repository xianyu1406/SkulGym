import unittest
from direction_gate import decode
def header():
    return ['sites missed first','1 0 70','tick calls positive']
class Condition(unittest.TestCase):
    def test_condition(self):
        q=decode(header()+['0 5 0','1 3 1','2 7 7','7 3 1'],6,70,1)
        self.assertEqual(q['counts'],dict(frames=3,calls=15,positive=8,mixed=1,outside=3))
        self.assertEqual(q['focus'],{'1':[3,1],'2':[7,7]})
    def test_missing_or_wrong_reader(self):
        with self.assertRaises(RuntimeError):decode(header(),3,65,None)
        for rows in [['1 3 4'],['2 1 0','1 1 0'],['0 0 0'],['0 1 0','0 1 0']]:
            with self.assertRaises(RuntimeError):decode(header()+rows,3,70,None)
if __name__=='__main__':unittest.main()
