from unittest import TestCase
from timing_window import shifted,OFFSETS,DASH,np
from mirror_contrast import moments

class TimeIntervention(TestCase):
    def test_original_and_moved(self):
        x=np.full(60,66,dtype='<i4');x[26:29]|=DASH
        prev=x.copy()
        for n in OFFSETS:
            q,issue=shifted(x,26,29,n)
            self.assertIsNone(issue)
            self.assertEqual(np.flatnonzero(q&DASH).tolist(),[26+n,27+n,28+n])
            self.assertTrue(np.array_equal(q&~DASH,x&~DASH))
        self.assertTrue(np.array_equal(x,prev))
    def test_overlap_is_not_repaired(self):
        x=np.zeros(60,dtype='i4');x[10:14]=x[17]=DASH
        self.assertEqual(shifted(x,10,14,3)[1],'another dash')
        self.assertEqual(shifted(x[:14],10,14,-3)[1],'right censored')
    def test_opportunity_end_does_not_include_a_later_hit(self):
        x=np.ones(5,dtype='i4')
        data=dict(live=x*11,held=x*0,defensive=x,sent=x*32,pressed=x*32,ready=x,action=x*2,nForecast=x,
            hp=100-x,damage=x*10,taken=np.array([5,6,6,7,40]))
        v=moments(data,dict(pressed=32),(4,6))
        self.assertEqual(v['observed']['4']['taken'],2)
        self.assertEqual(v['observed']['4']['defensive_edges'],4)
        self.assertIsNone(v['observed']['6'])
if __name__=='__main__':unittest.main()
