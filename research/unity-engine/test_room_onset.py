import unittest
import numpy as np
from room_onset import summarize

class Onset(unittest.TestCase):
    def test_terminal_after_control(self):
        m={k:np.zeros(5)for k in 'tick hp shield dashCd risk9 expectedStrike requested footX footY enemyCount why skull pressed taken damage'.split()}
        m['taken'][3:]=4;m['pressed'][2]=33
        q=summarize(m,{0:'x'},2,5,dict(taken=12,damage=7))
        self.assertEqual(q['loss'],12)
        self.assertEqual(q['output'],7)
        self.assertEqual([(d['tick'],d['offset'],d['amount'])for d in q['hits']],[(2,0,4),(4,2,8)])
        self.assertEqual((q['dash'],q['attack'],q['swap']),(1,0,0))
        h=summarize(m,{0:'x'},0,2,dict(taken=12,damage=7))
        self.assertEqual((h['loss'],h['output'],h['hits']),(0,0,[]))
