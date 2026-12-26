import unittest
from store_funnel import visit,merge,tier,receipt
def pick(tick=2,**kw):
    return {**dict(tick=tick,kind='refresh',cost=20,matched=1,currency='',aligned=True,pressed=True,
      window=13,debit_after=1,effect_after=5,cash=200,reserve=43,value=55,
      quote=dict(cost=20,value=55,scored=True,net=1)),**kw}
def row(actions):
    return dict(actions=actions,ticks=100,min_tick=0,samples=5,room_ids=[3,4],bone_samples=0,bone_quotes=0,wallet_quotes=0)
class OpportunityTest(unittest.TestCase):
    def test_currency_is_not_payment(self):
        self.assertEqual(receipt(pick()),'effect')
        for change in [dict(pressed=False),dict(aligned=False),dict(cost=0),dict(currency='Other'),
                dict(debit_after=3),dict(effect_after=None),dict(matched=2),dict(quote=None)]:
            self.assertNotIn(receipt(pick(**change)),('debit_only','effect'))
        self.assertEqual(receipt(pick(currency='Gold',effect_after=None)),'debit_only')
        for change in [dict(effect_after=13),dict(effect_after=0),dict(currency='Gold',debit_after=15)]:
            with self.assertRaises(ValueError):receipt(pick(**change))
    def test_selective_confirmation(self):
        food=pick(22,kind='food',value=70,currency='Gold',effect_after=None)
        buy=pick(60,kind='Item',value=100,currency='Gold')
        leave=pick(95,kind='gate',quote=dict(cost=22,value=-100,scored=True,net=.16),cost=0)
        r=visit(row([pick(),food,pick(40),buy,leave]))
        self.assertEqual(r['payments'],{'refresh':40,'food':20,'Item':20})
        self.assertEqual(r['confirmed_shelf'],2)
        self.assertEqual(r['purchases_before_next_refresh'],1)
        self.assertEqual(r['last_gate'],'below_acceptance')
        self.assertEqual(r['higher_priority'],dict(food=1,Item=1))
        self.assertEqual(r['wallet_after_refresh_at_gate'],135)
    def test_missing_and_repeated_gate(self):
        r=merge([row([pick(10,kind='gate',cost=0),pick(96,kind='gate',cost=0,quote=None)])])
        self.assertEqual(r['totals']['gate_attempts'],2)
        self.assertEqual(r['totals']['departures'],{'absent':1})
        self.assertEqual(merge([])['totals']['visits'],0)
        self.assertEqual(tier(dict(cost=4,net=1,value=-100,scored=False)),'unpriced')
        with self.assertRaises(ValueError):visit(row([pick(43),pick(22)]))
if __name__=='__main__':unittest.main()
