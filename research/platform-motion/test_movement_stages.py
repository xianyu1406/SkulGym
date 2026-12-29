import unittest
from jump_witness import classify
from movement_stages import annotate,contact_segment,contacts,summary
from test_jump_witness import flat,frame


def prepare(rows):
    for r in rows:
        r.update(stage="example",phase=0.15,evade=False,immune=True,fight=True,
                 why="",clock=1/60,taken=0)
    return rows


class EventTest(unittest.TestCase):
    def test_control(self):
        rows=prepare(flat())
        c=classify(rows,0)
        events=contacts(rows,[c])
        self.assertEqual(events[0]["status"],"primary")
        a=annotate(rows,c)
        self.assertTrue(a["same_motion"])
        a["extended"]=False
        self.assertEqual(summary([a],events)["same"]["mean"],3)
        rows[1]["key"]=32
        rows[2]["held"]=32
        self.assertFalse(annotate(rows,c)["same_motion"])

    def test_single_use(self):
        rows=prepare(flat())
        rows[3]["ground_jump"]=rows[4]["ground_jump"]=2
        events=contacts(rows,[classify(rows,0)])
        self.assertEqual([u["status"]for u in events],["primary","consumed"])

    def test_no_contamination(self):
        rows=prepare(flat())
        rows[1]["room"]=2
        self.assertIsNone(contact_segment(rows,1)["edge"])
        self.assertEqual(contacts(rows,[classify(rows,0)])[0]["status"],"unmatched")
        rows[1]["room"]=1
        rows[1]["form"]="after"
        self.assertIsNone(contact_segment(rows,1)["edge"])

    def test_extended(self):
        rows=prepare([frame(0,16),frame(1,0,16)]+[frame(k)for k in range(2,10)])
        rows[9]["air_jump"]=1
        c=classify(rows,0)
        self.assertFalse(c["accepted"])
        event=contacts(rows,[c])[0]
        self.assertEqual(event["status"],"extended")
        self.assertEqual(event["source"]["age"],9)
        self.assertTrue(event["source"]["release"])
        self.assertIsNone(contact_segment(rows,9,6)["edge"])

    def test_later_edge(self):
        rows=prepare([frame(0,16),frame(1,0,16)]+[frame(k)for k in range(2,10)])
        rows[9]["air_jump"]=1
        rows[7]["key"]=16;rows[8]["held"]=16
        case=contacts(rows,[classify(rows,0),classify(rows,7)])
        self.assertEqual(case[0]["source"]["edge"],7)


if __name__=="__main__":
    unittest.main()
