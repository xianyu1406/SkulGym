import unittest
from shelf_calibration import (price_of_cash, forecast, shortlist, evaluate, earliest, inspect, predict, report)


def article(i):
    return dict(token=i,kind="DroppedGear",unit="Gold",available=True,family="equipment",
                price=i*10,offer="Item|v%d|A|B|Common"%i)


def snapshot(t, silver, items=None):
    return dict(frame=t,room=2,map="shop",skull="m",nextSkull="",slots=[""]*9,
                gold=silver,bones=22,items=[],seen=items or [],stage=0)


def quoted(view):
    return dict(frame=view["frame"],room=2,map="shop",slots=[""]*9,items=[],gold=view["gold"],
             bones=22,skull="m",backup="",foodReserve=0,chosen="plan end",bids=[
        dict(kind=q["kind"],price=q["price"],offer=q["offer"],action="Item",id=q["token"],marginal=20.,
             reason="equipment delta",currency="Gold",replace=-1,value=90.) for q in view["seen"]])


def setup():
    states=[snapshot(8,250),snapshot(11,150,[article(i) for i in range(1,5)]),snapshot(20,140)]
    states[2]["room"]=3
    first=quoted(states[0])
    first["chosen"]="act refresh"
    bid=quoted(states[1])
    approved=dict(t=8,id=10,chapter="Chapter5",button=True,identity=True,usable=True,room=2,price=100,
                  cash=250,food=0,slots=first["slots"],group="refresh",
                  extra="samples 15 / slots 4 / expected 10.0 / cost 0.0 / useful 0.60",marginal=9.991)
    roll=dict(t=8,strict=True,all_four=3,paired=True,id=10,room=2,pre_stock=["older"],new_purchase=[])
    trigger=dict(signal="refresh",requests=[8],last=8,cash=250,debit=9)
    return states,[first,bid],dict(proposals=[approved]),dict(attempts=[roll],unmatched=[]),[trigger],"s1"


class Shelf(unittest.TestCase):
    def test_independent_flags(self):
        row=evaluate(*setup())
        result=row["cases"][0]
        self.assertTrue(result["target"]["utility"])
        self.assertTrue(result["target"]["recommended"])
        self.assertFalse(result["target"]["offered"])
        self.assertFalse(result["target"]["new_sale"])
        self.assertEqual(inspect([result])["direct"],1)
        self.assertEqual(report([row])["drop_one"]["s1"]["total"]["n"],0)

    def test_recognized_sale(self):
        states,docs,meta,proof,jobs,slot=setup()
        docs[1]["chosen"]="act Item v1"
        meta["proposals"].append(dict(t=11,button=True,group="equipment",id=1,price=10,
                                         room=2,offer=article(1)["offer"]))
        proof["attempts"].append(dict(t=11,group="equipment",paired=True,article="v1"))
        proof["attempts"][0]["new_purchase"]=[dict(t=11,item="v1",price=10)]
        jobs.append(dict(signal="equipment",requests=[11],last=11,debit=12,price=10,index=-1,proven=True))
        cases=evaluate(states,docs,meta,proof,jobs,slot)["cases"]
        self.assertEqual(inspect(cases)["new_items"],1)
        self.assertTrue(cases[0]["aligned"])
        proof["attempts"][0]["pre_stock"].append("v1")
        x=evaluate(states,docs,meta,proof,jobs,slot)["cases"][0]
        self.assertFalse(x["target"]["new_sale"])
        self.assertTrue(x["target"]["any_sale"])
        self.assertFalse(x["aligned"])

    def test_amount_rules(self):
        args=setup()
        q=args[2]["proposals"][0]
        self.assertAlmostEqual(forecast(q,0)["price_scaled"],.009)
        self.assertAlmostEqual(price_of_cash(2,0,2765)*320,2.377,delta=.01)
        self.assertAlmostEqual(price_of_cash(4,1,1000)/price_of_cash(4,0,1000),.48)
        self.assertIsNone(forecast(dict(q,extra="none"),0))
        with self.assertRaises(ValueError):
            forecast(dict(q,price=300),0)
        with self.assertRaises(ValueError):
            forecast(dict(q,marginal=8),0)

    def test_insufficient_is_not_zero_item_power(self):
        args=setup()
        q=args[1][1]
        q["gold"]=0
        for b in q["bids"]:
            b.update(reason="insufficient",value=-100.)
        rows=shortlist(q,args[0][1]["seen"],dict(cash=0,rate=.1))
        self.assertTrue(all(x["positive"]==0 and x["marginal"] is None for x in rows))

    def test_not_using_future_replacement(self):
        z=setup()
        z[1][1]["bids"].pop()
        missing=evaluate(*z)["cases"][0]
        self.assertIsNone(missing["target"]["utility"])
        self.assertEqual(missing["exposure"]["reasons"],{"partial":1})
        z[1].extend([dict(quoted(z[0][1]),frame=33)])
        again=evaluate(*z)["cases"][0]
        self.assertIsNone(again["target"]["recommended"])
        z=setup()
        z[1][1]["frame"]=12
        z[1][1]["foodReserve"]=20
        altered=evaluate(*z)["cases"][0]
        self.assertIn("budget_changed",altered["exposure"]["reasons"])

    def test_right_censoring(self):
        data=setup()
        data[0].pop()
        v=evaluate(*data)["cases"]
        self.assertIsNone(v[0]["target"]["new_sale"])
        d=predict(v,"new_sale")
        self.assertEqual(d["rate_bounds"],[0.,1.])
        self.assertNotIn("brier",d)

    def test_probability_rounding(self):
        observed=evaluate(*setup())["cases"]
        model=predict(observed,"utility")
        self.assertAlmostEqual(model["brier"],.16)
        self.assertAlmostEqual(model["bias"],.40)
        self.assertLess(model["loss_limits"][0],.16)
        self.assertGreater(model["loss_limits"][1],.16)
        unknown=predict([],"new_sale")
        self.assertIsNone(unknown["rate_bounds"])

    def test_repeated_slot_and_order(self):
        sample=evaluate(*setup())
        with self.assertRaises(ValueError):
            report([sample,sample])
        data=setup()
        data[1][1]["frame"]=10
        data[1][1]["chosen"]="act something"
        with self.assertRaises(ValueError):
            evaluate(*data)


if __name__=="__main__":
    unittest.main()
