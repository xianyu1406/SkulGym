import unittest
from whole_game import number,bracket,estimate,ratio

class StageProgress(unittest.TestCase):
    def test_arrival_observation(self):
        a=[dict(frame=0,chapter='Castle',room=1),dict(frame=125,chapter='Chapter1',room=4),
           dict(frame=155,chapter='Chapter2',room=5)]
        r=bracket(a,[(100,3,'Chapter1',''),(200,7,'Chapter2','')],[(100,100,1.5),(200,100,3.9)],200)
        self.assertEqual(r['milestones']['2']['lower'],1.5)
        self.assertEqual(r['milestones']['2']['upper'],3.9)
        self.assertEqual(r['milestones']['2']['at'],155)
        self.assertIsNone(r['milestones']['3'])
        self.assertEqual(number('HardmodeChapter4'),4)
        self.assertEqual(number('Chapter11'),0)
    def test_bad_timing(self):
        with self.assertRaises(RuntimeError):bracket([],[],[(18,18,1),(23,4,2)],23)
        with self.assertRaises(RuntimeError):bracket([],[(17,1,'Chapter1','')],[(18,18,2)],18)
        with self.assertRaises(RuntimeError):bracket([dict(frame=20,chapter='Castle')],[],[(18,18,2)],18)
    def test_require_common_ending(self):
        arrival={'lower':10,'upper':11,'at':960}
        v=dict(frames=240000,wall=320,setup=4,seconds=3150,private=1100,resources=345,
               decision=True,terminal='victory',issues=[],times={str(k):arrival for k in range(2,6)})
        base=estimate([v,v]);actual=estimate([dict(v,wall=246),dict(v,wall=254)])
        self.assertAlmostEqual(ratio(base,actual)['end']['wall']['old_over_new'],320/250)
        early=estimate([v,dict(v,decision=False,terminal='death',wall=80,times=dict(v['times'],**{'4':None,'5':None}))])
        comparison=ratio(base,early)
        self.assertNotIn('end',comparison);self.assertNotIn('4',comparison)
        self.assertEqual(comparison['3']['old_over_new'],[10/11,11/10])
        self.assertEqual(early['clients'],2)
        self.assertEqual(early['time_by_stage']['5']['reached'],1)

if __name__=='__main__':unittest.main()
