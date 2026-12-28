import unittest
from map_readback import check,windows,locate


def record(kind,t,done,last,room=1,blocked=0,scene="floor"):
    return dict(kind=kind,offset=t,tick=done,done=done,last_tick=last,observations=last+1,
                button=1 if last>=0 else 0,room=room,blocked=blocked,dialogue=0,map=scene,pending=int(blocked))


def sample():
    return [record("begin",0,0,-1),record("observation",1,0,0),
            record("observation",21,20,20,blocked=1,scene=""),
            record("observation",81,80,80,room=2),record("observation",121,120,120,room=2),
            record("observation",126,125,125,room=2,blocked=1),record("export",200,130,129,room=2),
            record("quit",240,130,129,room=2),record("cleanup-start",250,130,129,room=2),
            record("cleanup-end",260,130,129,room=2),record("close",275,130,129,room=2)]


class BoundaryTests(unittest.TestCase):
    def test_complete_and_censored(self):
        obs,bins,data=check([1]*130,sample())
        spans=windows(130,obs)
        self.assertEqual(len(spans),2)
        self.assertEqual(spans[0]["controls"],60)
        self.assertTrue(spans[0]["missing_map"])
        self.assertEqual(spans[0]["wall_ticks"],60)
        self.assertEqual(spans[1]["controls"],5)
        self.assertTrue(spans[1]["censored"])
        self.assertNotIn("wall_ticks",spans[1])

    def test_phase_context(self):
        marks=sample()
        obs,_,_=check([1]*130,marks)
        action=dict(offset=22,tick=20,phase="action",room=1,completed=20,active=True,after_controls=False)
        a=locate(marks,obs,action,1000)
        self.assertFalse(a["after_quit"])
        self.assertEqual(a["next_ready"],80)
        quit_event=dict(action,offset=265,tick=129,phase="quit",completed=130,active=False,after_controls=True)
        b=locate(marks,obs,quit_event,1000)
        self.assertEqual(b["since_cleanup_end_ms"],5)
        self.assertTrue(b["after_quit"])
        self.assertIsNone(b["next_ready"])

    def test_no_cleanup_is_an_observation(self):
        records=[r for r in sample()if "cleanup"not in r["kind"]]
        obs,_,_=check([1]*130,records)
        v=locate(records,obs,dict(offset=248,tick=129,completed=130,phase="quit",room=1,active=False,after_controls=True),1000)
        self.assertIsNone(v["since_cleanup_start_ms"])

    def test_missing_or_duplicate_records(self):
        events=sample()
        for i in (0,1,4,6,7,8,9,10):
            with self.subTest(i=i):
                self.assertRaises(ValueError,check,[1]*130,events[:i]+events[i+1:])
        self.assertRaises(ValueError,check,[1]*130,events[:2]+[events[1]]+events[2:])
        self.assertRaises(ValueError,check,[],events)

    def test_reject_mismatched_button_and_time(self):
        for k,v in (("kind","other"),("last_tick",19),("observations",35),("offset",400),("button",2),("done",30)):
            arr=sample()
            arr[2][k]=v
            with self.subTest(k=k):self.assertRaises(ValueError,check,[1]*130,arr)


if __name__=="__main__":
    unittest.main()
