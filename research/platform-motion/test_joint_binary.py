import io
import struct
import unittest
from joint_binary import events, MAGIC, BODY,MOTOR,LIFE,UNIT,VALUE,HEAD,DECK,motion,PATHS


def packet():
    data=MAGIC+struct.pack("<iq",22,1000000)
    data+=struct.pack("<B3i",1,8,1,1)+DECK.pack(-12,14,0,0,0,0)+struct.pack("<2i",0,0)
    data+=struct.pack("<B3i",2,30,8,1)+b"\x03abc"+struct.pack("<2i",2,0)
    data+=BODY.pack(1,0,0,.2,1,1,0,1,0,0,1,0,0,0,0,0,-1,0)
    data+=MOTOR.pack(.08,.07,.23,.01,.1,2.9,15,2,10,3)
    data+=LIFE.pack(74,9,1.2,0,12,0,22,3,1)
    data+=struct.pack("<2iB",1,0,0)+UNIT.pack(-1,6,0,2,0,.01,0,.25,1,.75,0,1,0)
    data+=struct.pack("<q",640)+HEAD.pack(1,1,0,0,27,0,0,0)
    data+=VALUE.pack(0,0,1,22,0,0,0,0,.2,0,1,0,4,4,0,0)*4
    return data+struct.pack("<B3i",0,1,1,30)

class Wire(unittest.TestCase):
    def test_roundtrip(self):
        r,=events(io.BytesIO(packet()))
        self.assertEqual(r["life"]["landed"],3)
        self.assertEqual(r["options"]["joint"]["id"],-1)
        self.assertEqual(r["geometry"]["decks"][0]["right"],14)
    def test_reject(self):
        x=packet()
        for v in (x[:-1],x+b"!",b"Z"+x[1:],x[:-5]+b"\x00"*5,x[:8]+struct.pack("<i",21)+x[12:]):
            with self.assertRaises(ValueError):list(events(io.BytesIO(v)))
    def test_actions(self):
        self.assertEqual(len(PATHS),17)
        self.assertEqual(motion(0,0),0)
        self.assertEqual(motion(2,0),24)
        self.assertEqual(motion(12,0),26)
        self.assertEqual(motion(16,11),2)
        self.assertEqual(motion(16,12),34)
        for k in range(17):
            self.assertNotEqual(motion(k,0)&3,3)
if __name__=="__main__":unittest.main()
