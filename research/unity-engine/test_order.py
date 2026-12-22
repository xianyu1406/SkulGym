from order_watch import contrast,before_frame
import unittest

class HitTest(unittest.TestCase):
    def event(self):
        return dict(valid=True,paired=True,roll_link=True,physical_steps=1,members=[[1],[2]],all_targets=[[1],[2]],
           player=[0],before_rng=[1,2,3,4],actual_order=[[1],[2]],rolls=[2,3],draw_rng=[[1],[2]],applied=[2,3],damage_end=5)
    def test_grouped_roll(self):
        r=self.event()
        c=contrast(r,dict(r,actual_order=[[2],[1]]))
        self.assertTrue(c['matched']and c['changed']and c['same_total']and c['same_roll'])
        self.assertFalse(c['same_effect_mapping'])
        c=contrast(r,dict(r,actual_order=[[2],[1]],applied=[3,2]))
        self.assertTrue(c['same_effect_mapping'])
    def test_unidentified(self):
        r=self.event()
        self.assertFalse(contrast(r,dict(r,roll_link=False))['matched'])
        self.assertFalse(contrast(r,dict(r,player=[1]))['matched'])
        self.assertFalse(contrast(r,dict(r,before_rng=[4,3,2,1]))['matched'])
        self.assertIsNone(before_frame(dict(enemyIds=[1,2]),5))
    def test_geometry_before_attack(self):
        s=dict(enemyIds=[1,2],enemyNames=['a','a'],enemies=list(range(26)),enemyBoxes=list(range(8)))
        self.assertNotEqual(before_frame(s,1),before_frame(s,2))
        self.assertEqual(before_frame(s,2),before_frame(dict(s,enemyIds=[201,202]),202))
if __name__=='__main__':unittest.main()
