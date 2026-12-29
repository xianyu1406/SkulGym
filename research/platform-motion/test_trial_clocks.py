import unittest
from action_outcomes import f32
from trial_clocks import actual_reference, replay
from receiver_interval import gates


def history(mode, origin=1., stamp=1.04, gap=.242):
    events, replies = [], []
    frames = [dict(tick=str(i), room="1", focus="3") for i in range(40)]
    for i,t,first,prev,second,ack,obj in (
        (1,origin,-60.,-40,-60.,-1,0), (30,origin+gap,origin,1,stamp,1,6)):
        second=f32(second)
        now=f32(t)
        options=gates(now,f32(first),True,second if ack>=0 else None)
        actual=actual_reference(mode,f32(first),second,now)
        allow=f32(now-actual)>=f32(.209)
        detail=dict(tick=str(i),last=prev,previous="0")
        events.append(dict(detail,clock=now,former=actual,delta=f32(now-actual),logic="0",
                      wall=str(int(not allow)),fire=str(int(allow))))
        replies.append(dict(detail,room="1",now=now,original=first,ack=ack,object=obj,later=second,effective=actual,
                       before=str(int(options["original"])),after=str(int(options["full"])),
                       shorter=str(int(options["short"])),selected=str(int(allow))))
    return events,replies,frames,{1:(1,6,f32(stamp)),30:(1,7,1.75)},mode


class TestClocks(unittest.TestCase):
    def test_truth_table(self):
        for mode, expected in (("observe",[1,30]),("apply",[1]),("receipt",[1,30])):
            self.assertEqual(replay(*history(mode))["accepted"],expected)
        self.assertEqual(replay(*history("receipt",gap=.205))["offered"],0)
        self.assertEqual(replay(*history("receipt",gap=.235))["accepted"],[1])
        self.assertEqual(replay(*history("receipt",gap=.235))["offered"],1)
        self.assertEqual(replay(*history("apply",gap=.3))["accepted"],[1,30])

    def test_each_verdict_is_checked(self):
        for key in ("after","before","shorter","selected"):
            args=history("receipt")
            p=args[1][-1]
            p[key]=str(1-int(p[key]))
            with self.assertRaises(ValueError):
                replay(*args)

    def test_different_receiver_or_unread_proposal(self):
        for k in (0,1,2,3):
            args=history("apply")
            if k==0:
                args[3].pop(1)
            elif k==1:
                args[3][1]=(1,7,f32(1.04))
            elif k==2:
                args[1].pop()
            else:
                args[2][30]["room"]="2"
            with self.assertRaises(ValueError):
                replay(*args)

    def test_bad_mode(self):
        with self.assertRaises(ValueError):
            actual_reference("unregistered",.5,.6,1.)


if __name__=="__main__":
    unittest.main()
