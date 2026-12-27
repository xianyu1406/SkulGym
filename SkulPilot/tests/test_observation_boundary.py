import unittest
from pilot.autoplay import reached_observation_boundary as reached
class Observation(unittest.TestCase):
    def test_new_boundary(self):
        x=dict(frame=720,room=3,chapter='Chapter4',map='alpha',hp=1,blocked=False,dialogue=False,stop=False,outcome='')
        self.assertTrue(reached(x,'Chapter4'))
        self.assertFalse(reached(x,''))
        self.assertFalse(reached(x,'HardmodeChapter4'))
        for key,value in [('outcome','death'),('frame',0),('map',''),('stop',True),('blocked',True),('dialogue',True),('hp',0)]:
            self.assertFalse(reached(dict(x,**{key:value}),'Chapter4'))
        self.assertEqual(x['frame'],720)
