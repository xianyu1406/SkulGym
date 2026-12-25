from unittest import TestCase
from historical_exposure import milestones,totals

class ExposureRates(TestCase):
    def example(self,seconds,hits,visit):
        return dict(wall=seconds,frames=100,terminal='budget'if visit else'death',
          live={'fighting':{'n':hits}},marks={'room_3':visit})
    def test_missing_milestones(self):
        row=self.example(1.,1,None)
        self.assertIsNone(milestones([row])['room_3']['median_s_upper'])
    def test_exposure_is_pooled_with_all_outcomes(self):
        a=self.example(3.,20,None)
        b=self.example(1.,12,dict(index=42,lower=.4,upper=.7))
        z=totals([a,b])
        self.assertEqual(z['rates']['fighting'],8.)
        self.assertEqual(z['rates']['any'],50.)
        self.assertEqual(z['marks']['room_3']['attempts'],2)
        self.assertEqual(z['marks']['room_3']['reached'],1)
        self.assertEqual(z['marks']['room_3']['median_index'],42)
        self.assertEqual(z['marks']['room_3']['median_s_lower'],.4)
