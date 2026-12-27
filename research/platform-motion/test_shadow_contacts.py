import unittest
from shadow_contacts import compare
class Shadow(unittest.TestCase):
    def setUp(self):
        self.context=dict(tick="130",room="2",goalX="4.875",x="4.5",y="-3.2")
        self.context["from"]="3"
        self.flow=dict(self.context,to="6",planStage="1",choice="5",alternativeChecks="1",
              redirectedEdges="1",version="2",age="0",guided="1",mask="18",proposedMask="18")
        self.pair=dict(self.context,to="5",goal="6",marks="1",filtered="1",altTo="4",
              firstChanged="1",changed="1",micros="123",copyMatch="1")
    def test_real_intervention(self):
        result=compare(self.pair,self.flow)
        self.assertTrue(result["changed"]and result["launched"]and result["shape_matched"])
        self.assertFalse(compare(dict(self.pair,altTo="5",firstChanged="0"),self.flow)["changed"])
        self.assertFalse(compare(dict(self.pair,copyMatch="0"),self.flow)["shape_matched"])
    def test_unknown_or_inconsistent_inputs(self):
        for change in [dict(goal="9"),dict(x="0"),dict(goalX="6"),dict(firstChanged="0"),
                       dict(to="8"),dict(micros="NaN"),dict(changed="0")]:
            self.assertRaises(ValueError,compare,dict(self.pair,**change),self.flow)
if __name__=="__main__":unittest.main()
