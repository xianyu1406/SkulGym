import struct
import unittest

from audit_route_inputs import align, COORDINATES, IDENTITY, TARGETS, rows


class BindingTest(unittest.TestCase):
    def setUp(self):
        self.solver={k:"0" for k in COORDINATES+IDENTITY+TARGETS}
        self.solver.update(index="0",marks="1",to="3",altTo="2",version="4")
        self.pair=dict(self.solver,copyMatch="1",firstChanged="1",changed="1")
        self.state=dict(tick="0",mask="16",room="0",version="4",to="0",choice="3",redirectedEdges="1",
                        alternativeChecks="0",planStage="1",x="0",y="0",goalX="0")
        self.state["from"]="0"
        self.tape=struct.pack("<I",16)

    def test_links(self):
        result=align([self.solver],[self.pair],[self.state],self.tape)
        self.assertEqual(result,[dict(tick=0,issued=16,to=3,off=2,changed=True)])
        self.assertRaises(ValueError,align,[],[],[],self.tape)
        self.assertRaises(ValueError,align,[],[],[self.state],self.tape)
        self.assertRaises(ValueError,align,[self.solver],[self.pair],[self.state],self.tape+b"x")
        self.assertRaises(ValueError,align,[self.solver],[self.pair],[self.state],struct.pack("<I",17))
        self.assertRaises(ValueError,align,[self.solver],[],[self.state],self.tape)
        self.assertRaises(ValueError,align,[self.solver],[self.pair],[self.state]*2,self.tape)

    def test_negative_controls(self):
        for k in IDENTITY+TARGETS+COORDINATES+["copyMatch","firstChanged","changed"]:
            value=str(1+int(self.pair[k]))
            with self.subTest(field=k):
                self.assertRaises(ValueError,align,[self.solver],[dict(self.pair,**{k:value})],[self.state],self.tape)
        for k in ("room","from","version","choice","x","goalX","alternativeChecks"):
            with self.subTest(state=k):
                self.assertRaises(ValueError,align,[self.solver],[self.pair],[dict(self.state,**{k:"-3"})],self.tape)

    def test_input_shape(self):
        for text in ("", "a\ta\n", "a\tb\n0\n", "a\n0\t1\n"):
            with self.assertRaises(ValueError):
                list(rows(text))
        self.assertRaises(ValueError,align,[dict(self.solver,x="nan")],[self.pair],[self.state],self.tape)


if __name__=="__main__":
    unittest.main()
