import unittest,json
from chapter_chain import totals,verify_doc
from climb_report import draw
class Check(unittest.TestCase):
    def setUp(self):
        self.x=dict(label='one',input='k',initial='s',receipt='proof',level=2,count=60,confirmed=1,missing=0,mismatches=0,
           readings=2,host=3.25,post_seconds=.25,peak=122,cpu=3,joint_checked=True,
           proof=dict(exported=True,clean_reload=True,same_bytes=True,in_progress=False,status='victory',returned=True,
             result_screen=True,wins_after=3,wins_before=2,mirror_after=2,permanent_after=True,permanent_before=False,
             dark_after=2,dark_before=-1),
           events=dict(six_clues=10,dark=30,king=46),samples=[dict(control=t,wall=t/30,game=13+(t>0),hp=8,limit=35,
               clues=4 if not t else 6,room=i,chapter='HardmodeChapter3'if not t else 'HardmodeChapter6',cash=10,bones=2,quartz=1)
               for i,t in enumerate([0,60],1)])
    def test_clocks(self):
        v=totals(self.x)
        self.assertEqual(v['controls_hz'],30.)
        self.assertEqual(v['game_ratio'],.5);self.assertAlmostEqual(v['total_ratio'],1/3.25)
        self.assertTrue(v['achieved']);self.assertEqual(v['hp'],8)
    def test_partial(self):
        for k in ('exported','same_bytes','clean_reload','returned','result_screen','permanent_after'):
            with self.assertRaises(ValueError):totals(self.x|dict(proof=self.x['proof']|{k:False}))
        with self.assertRaises(ValueError):totals(self.x|dict(events=dict(dark=42,king=33,six_clues=3)))
        with self.assertRaises(ValueError):totals(self.x|dict(proof=self.x['proof']|dict(dark_before=2)))
        with self.assertRaises(ValueError):totals(self.x|dict(count=61))
    def test_missing(self):
        self.x['samples'][1]['game']=12
        with self.assertRaises(ValueError):totals(self.x)
    def test_page(self):
        self.x['summary']=totals(self.x)
        a=dict(schema='chapter-chain/v1',runs=[self.x])
        self.assertEqual(verify_doc(a)['achieved'],1)
        txt=draw(a);self.assertNotIn('@@RECORD@@',txt);self.assertNotIn('@@TAIL@@',txt)
        self.assertEqual(txt,draw(json.loads(json.dumps(a,sort_keys=True))))
        with self.assertRaises(ValueError):verify_doc(a|dict(runs=[self.x,self.x]))
if __name__=='__main__':unittest.main()
