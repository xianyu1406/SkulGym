from dash_question import assignment,modify,contrasts
import unittest

class Shift(unittest.TestCase):
    def setUp(self):
        self.x=[1]*400;self.x[33]=34
        self.t=[int(i>=100)for i in range(len(self.x))]
    def test_control_frame(self):
        d=assignment(self.x,self.t)
        self.assertEqual((d['event'],d['earlier'],d['later'],d['end']),(100,33,93,280))
        for k,first,last in [('original',34,1),('release',2,1),('extra',34,33),('move',2,33)]:
            z=modify(self.x,d,k)
            self.assertEqual((z[33],z[93]),(first,last))
            self.assertEqual(z[:33],self.x[:33])
            self.assertEqual(len(z),280)
        self.assertEqual(self.x[33],34)
    def test_invalid(self):
        self.assertFalse(assignment(self.x,[0]*400)['eligible'])
        self.assertFalse(assignment(self.x[:170],self.t[:170])['eligible'])
        self.x[32]|=32
        self.assertFalse(assignment(self.x,self.t)['eligible'])
        self.x[1]=3
        with self.assertRaises(ValueError):assignment(self.x,self.t)
    def test_complete(self):
        s=dict(original=12,release=18,extra=12,move=2)
        v=contrasts(s)
        self.assertEqual(v['interaction'],-16)
        self.assertEqual(v['move'],-10)
        del s['release']
        with self.assertRaises(ValueError):contrasts(s)
