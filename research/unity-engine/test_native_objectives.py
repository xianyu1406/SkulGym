import unittest
from native_objectives import normalized,settled

def state():
    return dict(highestMirror=2,mirrorWins=5,emperorEnding=True,hiddenLevel=2,rescued=15,darkQuartz=2000,witch=[0]*12,
                 continued=False,unlocked=['a','b'],missing=['c','e'],activeTech=['x'])

class Goals(unittest.TestCase):
    def test_requested(self):
        q=normalized(dict(clear=3,equipment='hold',challenge=1))
        self.assertEqual(q['challenge'],1)
        self.assertIsNone(q['witch_cap'])
        self.assertEqual(q['targets'],[])
    def test_pooling(self):
        a=state();b=dict(a,unlocked=['b','a','e'],missing=['c'],activeTech=['y'],darkQuartz=100)
        q=settled(a,b,dict(equipment='collect'))
        self.assertTrue(q['retained'] and q['same_traits'])
        self.assertEqual((q['change'],q['acquired']),(-1900,['e']))
        self.assertEqual(q['tech_exited'],['x'])
        self.assertEqual(q['tech_entered'],['y'])
        self.assertFalse(q['pool_kept'])
        self.assertFalse(settled(b,a,dict(equipment='hold'))['retained'])
        self.assertTrue(settled(a,a,dict(equipment='hold'))['pool_kept'])
