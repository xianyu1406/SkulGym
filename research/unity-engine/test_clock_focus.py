import unittest
from clock_focus import observe,classify,earliest
import numpy as np

def item(key,position=2.0,shop="item",price=5):
    return dict(interacting=key,room=3,map="x",x=position,y=4,
            objectIds=[key],objectNames=["drop"],stock=[shop],prices=[price],
            currency=["Gold"],objects=[1,.5,1,1,1,0])

class FocusTest(unittest.TestCase):
    def test_handles_can_change(self):
        self.assertEqual(classify(item(-10),item(702)),"same_observation")
        self.assertEqual(classify(item(-10,1.99),item(702)),"location")
        self.assertEqual(classify(item(42,shop="b"),item(42)),"content_or_state")
        self.assertEqual(classify(item(4,price=9),item(-42)),"content_or_state")
    def test_missing_is_not_equality(self):
        self.assertEqual(classify(None,None),"unresolved")
        self.assertEqual(classify(item(0),item(0)),"absent_both")
        self.assertEqual(classify(item(0),item(4)),"one_absent")
        x=item(4)
        for keys in [[],[4,4],[-5,7]]:
            self.assertIsNone(observe(dict(x,objectIds=keys)))
        self.assertIsNone(observe(dict(x,currency=[])))
        self.assertIsNone(observe(dict(x,x=float("nan"))))
    def test_origin_reconstruction(self):
        x=item(-25);x['x']+=2;x['objects'][0]-=2
        self.assertEqual(classify(x,item(2)),"same_observation")
    def test_disagreement_locations(self):
        self.assertEqual(earliest(np.array([False,False,True,True])),dict(n=2,first=2))
        self.assertEqual(earliest(np.zeros(4,dtype=bool)),dict(n=0,first=None))
if __name__=="__main__":unittest.main()
