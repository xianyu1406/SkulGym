import unittest
import io
import struct
from departure_forecast import read_path,matched_path,table,DATA


def path(keys=(18,2,2),deck=4):
    values=[struct.pack("<i",len(keys))]
    for i,k in enumerate(keys):
        values.append(DATA.pack(k,deck if i+1==len(keys)else -1,float(i+1),0.,0.,0,0))
    return read_path(io.BytesIO(b"".join(values)))


def sample():
    states={i:dict(mask="18" if i==0 else "2",x=str(i),y="0")for i in range(5)}
    record=dict(t=0,trajectory=dict(count=3,land=4))
    return record,dict(states=states)


class Outcomes(unittest.TestCase):
    def test_plan_continues_after_action_change(self):
        q,c=sample()
        report=matched_path(q,path((18,1,1)),4,c)
        self.assertEqual(report["matched"],1)
        self.assertEqual(report["first_key"],1)
        self.assertTrue(report["timely"])
        self.assertIsNone(report["first_error"])

    def test_residual_precedes_divergence(self):
        q,c=sample()
        c["states"][1]["x"]="2"
        stats=matched_path(q,path(),4,c)
        self.assertTrue(stats["pre_difference"])
        self.assertEqual(stats["first_error"],1)
        c["states"][0]["mask"]="0"
        self.assertFalse(matched_path(q,path(),4,c)["pre_difference"])

    def test_unobserved_support(self):
        q,c=sample()
        q["trajectory"]["land"]=None
        d=matched_path(q,path(),4,c)
        self.assertFalse(d["visible"]or d["correct"])
        self.assertIsNone(d["observed_dx"])
        self.assertTrue(d["target"])
        self.assertIsNone(table([])["gap"])

    def test_uncompleted_motion_cannot_count_as_arrival(self):
        q,c=sample()
        p=matched_path(q,path(deck=-1),4,c)
        self.assertFalse(p["target"] or p["correct"] or p["complete"])
        self.assertIsNone(p["observed_dx"])

    def test_no_steps_after_contact(self):
        with self.assertRaises(ValueError):
            read_path(io.BytesIO(struct.pack("<i",2)+DATA.pack(2,4,0,0,0,0,0)*2))
        with self.assertRaises(ValueError):
            path((2,3))


if __name__=="__main__":
    unittest.main()
