import unittest
from repeated_orders import bind_orders,stats


def price(t):
    b=dict(t=t,signal="equipment",id=8,action="Item trial",wallet=500,room=2,group="equipment",price=110,
           seen=bool(t),paired=bool(t),first_money=2)
    q=dict(t=t,button=True,id=8,room=2,action="Item trial",cash=500,price=110,offer="Item|trial",
           group="equipment",unit="Gold",replacing=3)
    return b,q


class RepeatedRequests(unittest.TestCase):
    def test_pending_until_payment(self):
        a,x=price(0);b,y=price(5)
        rows=bind_orders([a,b],[x,y],[],[500]*7+[390],[2]*8)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["debit"],7)
        self.assertTrue(rows[0]["proven"])
        self.assertEqual(stats({"one":rows})["equipment"]["requested_slot"],2)

    def test_changes(self):
        a,x=price(0);b,y=price(5)
        wallet=[500]*7+[390];room=[2]*8
        self.assertEqual(len(bind_orders([a,b],[x,dict(y,id=2)],[],wallet,room)),2)
        self.assertEqual(len(bind_orders([a,b],[x,y],[dict(frame=3,chosen="act food")],wallet,room)),2)
        wallet[3]=480
        self.assertEqual(len(bind_orders([a,b],[x,y],[],wallet,room)),2)

    def test_separate_debits(self):
        a,x=price(0);b,y=price(5)
        a.update(seen=True,paired=True)
        wallet=[500]*2+[390]*3+[500]*2+[390]
        rows=bind_orders([a,b],[x,y],[],wallet,[2]*8)
        self.assertEqual(len(rows),2)

    def test_multiple_changes(self):
        b,y=price(5)
        with self.assertRaises(ValueError):
            bind_orders([b],[y],[],[500]*6+[480,390],[2]*8)


if __name__=="__main__":unittest.main()
