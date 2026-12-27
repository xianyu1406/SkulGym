import unittest
from exception_trace import align,scan

class Timeline(unittest.TestCase):
    def test_edge(self):
        a=scan(['Loaded Objects now: 9','NullReferenceException: check','  at Stage.Claim () [foo]', 'Loaded Objects now: 8','Exception: y'])
        self.assertEqual(len(a['records']),2)
        self.assertEqual(a['records'][0]['previous_unload'],1)
        self.assertEqual(a['records'][0]['next_unload'],4)
        self.assertIsNone(a['records'][1]['next_unload'])
        self.assertEqual(a['records'][0]['method'],'Stage.Claim')
    def test_ambiguity(self):
        r=[dict(line=i,method='X.Y') for i in (2,7)]
        m=[dict(kind='Exception',method='X:Y()')]
        self.assertTrue(align(r,m*2)['identical'])
        self.assertFalse(align(r,m)['identical'])
        self.assertEqual(align(r,m)['unmatched'],2)
        self.assertTrue(align([],[])['identical'])
