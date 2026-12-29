import io
import unittest
from live_release import available_health, compare_path, PATH, encode, QUERY
from test_observation_packets import make_contact
from threat_stream import BITS


class ControlledReplay(unittest.TestCase):
    def test_contact_limit(self):
        x = make_contact()
        y = dict(seq=1,tick=3,victim=-9,current=0,maximum=35,raw=47,credit=35)
        self.assertEqual(available_health([x,make_contact(True)],[y]),1)
        for change in (dict(maximum=36),dict(current=float("nan")),dict(seq=2)):
            with self.assertRaises(ValueError):
                available_health([x],[dict(y,**change)])

    def test_capture_before_replay(self):
        q=dict(t=9,key=2,held=8,flags=1 << BITS.index("collected"),risk=[])
        x=dict(tick=9,origin=2,age=7,room=4,version=3,source=5,target=0,goal=0,op=2,
               held=8,current=2,goalX=3.5,known=1,boxes=0)
        observed=dict(x,to=0,movement=2,land=3.25,delay=0,second=-1,boost=-1,guided=1)
        n=dict(t=2,closed=9,delay=7,now=2,before=8)
        self.assertEqual(len(encode(q,x,observed,n)), QUERY.size)
        with self.assertRaises(ValueError):
            encode(q,x,dict(observed,target=1),n)
        with self.assertRaises(ValueError):
            encode(q,x,observed,dict(n,now=24))

    def test_rollout_alignment(self):
        r = dict(new_first=24,new_leave=1,new_land=16,new_deck=0,new_roof=0,new_wall=0,
                 new_exposed=0,new_warnings=0,new_x=1,new_y=-2)
        wire = PATH.pack(24,1,16,0,0,0,0,0,1,-2)
        self.assertEqual(compare_path(io.BytesIO(wire),r,"new")["land"],16)
        with self.assertRaises(ValueError):
            compare_path(io.BytesIO(wire),dict(r,new_warnings=1),"new")


if __name__ == "__main__":
    unittest.main()
