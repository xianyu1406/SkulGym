import unittest
from close_boundary import reconcile


def case(late=True):
    role="last"if late else "now"
    k=10 if late else 5
    def mark(kind,t,p=1):return dict(kind=kind,offset=t,pending=p,room=8,done=100)
    timeline=[mark("export",1),mark("quit",3),mark("cleanup-start",k),mark("cleanup-end",k+1),mark("close",15,0)]
    checks=[dict(order=role,controls=100,same=1,deferred=int(late),event=event,offset=t,unity=frame,pending=1)
            for event,t,frame in [("selected",4,5),("update",7,6),("update",8,7),("update",9,8),("application-quit",12,8),("shutdown",14,8)]]
    return dict(controls=100,hz=10000,boundaries=timeline),checks,role


class TestExit(unittest.TestCase):
    def test_placement(self):
        for value in [True,False]:
            v=reconcile(*case(value))
            self.assertEqual(value,v["deferred"])
            self.assertEqual(v["unity"],[5,6,7,8,8,8])

    def test_return_without_successful_entry(self):
        trace,sequence,arm=case()
        trace["boundaries"].insert(2,dict(kind="load-end",offset=8,pending=0,room=8,done=100))
        for r in trace["boundaries"][3:]:r["pending"]=0
        for r in sequence[3:]:r["pending"]=0
        v=reconcile(trace,sequence,arm)
        self.assertEqual((v["at_cleanup"],v["returned_before_cleanup"],v["entered_before_cleanup"]),(0,1,0))

    def test_missing_or_wrong_order_rejected(self):
        for field,value in (("controls",101),("same",0),("event","quit"),("unity",99),("offset",2),("order","now")):
            trace,s,arm=case()
            s[2][field]=value
            with self.assertRaises(ValueError):reconcile(trace,s,arm)
        a,s,b=case()
        a["boundaries"][2]["offset"]=4
        with self.assertRaises(ValueError):reconcile(a,s,b)
        a,s,b=case()
        a["boundaries"].append(a["boundaries"][2])
        with self.assertRaises(ValueError):reconcile(a,s,b)
