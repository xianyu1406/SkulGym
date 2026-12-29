import unittest
from moving_exposure import segments,touches,horizon,report,local,attack_inputs
from threat_stream import BITS
from cooldown_receipts import MARKS
def actor(i,x=0.,key=0,last=0,evade=False):
    return dict(t=i,room=1,flags=1|(1<<BITS.index("evading") if evade else 0),
             source=9,box=[],risk=[],x0=x,y0=0.,width=.3,height=1.,
             key=key,held=last,sampled=262143,moving=0)
def block(x,on=0,v=0.):
    return (5,0,x-.5,-.2,x+.5,1.2,v,0.,on)
def draw():
    rows=[actor(i)for i in range(14)]
    for i in range(2,12):rows[i]["box"]=[block(0,int(i in (3,4,5,9,10)))]
    rows[2].update(key=32,moving=3)
    for i in (3,4,5):rows[i].update(flags=1|(1<<BITS.index("evading")),x0=2.)
    rows[3].update(held=32)
    rows[13]["box"]=[block(.1,1)]
    return rows

class ExposureTest(unittest.TestCase):
    def test_distinct_activations(self):
        a=draw()
        p,r,_,_=segments(a)
        self.assertEqual(len(p),2)
        self.assertEqual([q["count"]for q in p],[2,1])
        self.assertTrue(p[1]["reappearance"])
        self.assertTrue(r[2]["at_open"])
        self.assertEqual((r[0]["start"],r[0]["end"]),(3,5))
        self.assertEqual(r[0]["touches"],[])
        self.assertEqual(r[1]["touches"],[9,10])

    def test_room_boundary(self):
        s=draw()
        s[4]["room"]=2
        s[4]["source"]=11
        spans,runs,_,_=segments(s)
        self.assertEqual(len(runs),5)
        self.assertEqual(runs[1]["source"],11)
        self.assertTrue(runs[2]["at_open"])

    def test_projection(self):
        r=actor(0)
        r["box"]=[block(2,0,-.5)]
        x=horizon(r)
        self.assertNotIn(5,x["active"])
        self.assertIn(5,x["moving"])
        self.assertFalse(touches(r["box"][0],r))

    def test_previous_charge(self):
        p=draw()
        a,e,f,v=segments(p)
        receipt=[dict(action="",flags=1<<MARKS.index("ready"))for q in p]
        loss=dict(t=10,room=1,owner=9,shot=0,attribution="linked",amount=5)
        outcome=local(p,receipt,2,e,f,v,{10:[loss]})
        self.assertEqual(outcome["onset"],1)
        self.assertEqual(outcome["ready"],4)
        self.assertEqual(outcome["finished"],4)
        self.assertEqual(outcome["pulses"][0]["intersects_origin"],[1,2,3])
        self.assertEqual(outcome["pulses"][0]["intersects_later_body"],[])
        self.assertEqual(outcome["damage"][0]["lead"],8)
        hurt=attack_inputs(p,receipt,e,f,v,{10:[loss]})
        result=report([dict(observations=len(p),ranges=a,activations=e,damage=hurt,requests=[outcome],visible=10,warnings=1)])
        self.assertEqual(result["prior_position_crossed"],1)
        self.assertEqual(result["coincident"],1)

    def test_no_visibility(self):
        y=report([])
        self.assertEqual(y["cases"],0)
        self.assertEqual(y["requests"]["warning"]["ready"]["n"],0)


if __name__=="__main__":unittest.main()
