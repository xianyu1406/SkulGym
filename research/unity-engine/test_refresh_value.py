import unittest,copy
from refresh_value import classify,outcomes,report,unit_cost
from refresh_source import enrich
def transaction(i):
    return dict(gold=1000,reserved=100,price=180,probability=.23,fee=0.,expected=2.0,chapter=5,stage=1,purchased=False,
        proof=dict(issued=True,same_frame=True,next_delta=180,old_confirmation=False),
        post=dict(lag=30,aligned=True,changed_ids=True,unchanged=True,items=[
            dict(gain=(i if j==0 else -2.),evaluated=True,price=600,slot=j)for j in range(4)]))
class Shelf(unittest.TestCase):
    def test_payment(self):
        t=transaction(15)
        for p in (dict(issued=False),dict(same_frame=False),dict(next_delta=None),dict(next_delta=179)):
            self.assertIsNone(classify(t|dict(proof=t['proof']|p))['positive'])
        for d in (dict(lag=241),dict(unchanged=False),dict(changed_ids=False),dict(aligned=False)):
            self.assertIsNone(classify(t|dict(post=t['post']|d))['positive'])
        self.assertEqual(outcomes([t|dict(post=None)])['spent'],180)
    def test_missing_is_not_negative(self):
        t=transaction(5);t['post']['items'][0]['evaluated']=False
        self.assertIsNone(classify(t)['positive'])
        t['post']['items'][0]['price']=721
        self.assertFalse(classify(t)['positive'])
        t['post']['items'][0]['price']=720;t['post']['items'][0]['evaluated']=True
        self.assertTrue(classify(t)['positive'])
    def test_prices(self):
        self.assertEqual(unit_cost(5,1,100),.00009)
        self.assertAlmostEqual(unit_cost(4,1,2000),.48*unit_cost(4,0,2000))
        self.assertAlmostEqual(unit_cost(1,0,0),.0012+.0158*1.75)
        self.assertFalse(classify(transaction(4.0))['positive'])
        self.assertAlmostEqual(classify(transaction(14.0))['realized'],9.946)
    def test_cluster(self):
        a=transaction(12)|dict(fingerprint='same',shelf_only='shelf',composition='items')
        a['assessment']=classify(a)
        r=report([dict(trace='a',offers=[a]),dict(trace='b',offers=[a])])
        self.assertEqual(r['all']['actions'],2);self.assertEqual(r['first_per_context']['actions'],1)
        self.assertEqual(r['all']['observed_positive'],2);self.assertEqual(r['all']['purchases'],0)
        with self.assertRaises(ValueError):report([dict(trace='a',offers=[a])]*2)
    def test_current_identity_and_previous_index(self):
        names=['Item|A','Item|B','Item|C','Item|D']
        picks=[dict(id=k+1,index=k,price=600,currency='Gold',offer=name,marginal=20. if k==0 else -2.,
                    reason='equipment delta')for k,name in enumerate(names)]
        active=dict(frame=20,room=1,map='BlackMarket',slots=['sample'],items=['sample'],skull='one',backup='two',
            gold=1000,chosen='act refresh',foodReserve=100,bids=[dict(id=7,price=180,index=0,kind='CollectorReroll',action='refresh',
                  reason='value of new shelf',extra='samples 11 / slots 4 / expected 2.0 / cost 0.0 / useful 0.23')])
        post=active|dict(frame=40,chosen='act gate',bids=picks,gold=820)
        pre=dict(room=1,map='BlackMarket',chapter='HardmodeChapter5',stage=0,items=['sample'],gold=1000,
            stock=['','Item|Ground'],currency=['','Gold'],objectNames=['CollectorReroll/','DroppedGear/'],objectIds=[7,8],prices=[180,0])
        after=pre|dict(objectIds=[2,1,3,4,8],prices=[600,600,600,600,0],gold=820,
            stock=[names[1],names[0],names[2],names[3],'Item|Ground'],currency=['Gold']*5)
        m=dict(aligned=True,matched=1,pressed=True,quote=dict(cost=180),cost=180,currency='',kind='refresh',debit_after=1,effect_after=None,window=50)
        def assemble():
            return enrich(active,dict(actions=[]),[active,post],{20:pre,21:pre|dict(gold=820),40:after},{20:m})
        rec=assemble()
        self.assertEqual(rec['post']['index_drift'],2)
        self.assertTrue(rec['assessment']['positive'])
        altered=copy.deepcopy(picks);altered[0]['id']=8;post['bids']=altered
        self.assertIsNone(assemble()['assessment']['positive'])
if __name__=='__main__':unittest.main()
