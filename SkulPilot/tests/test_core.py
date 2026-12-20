"""Offline tests. No game, Steam profile or network access is used."""
import copy,gzip,json,hashlib,sys,tempfile,unittest,struct
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from pilot.options import choose_tech,CAPS,TECH,allowed,talents,tech_names
from pilot.config import RunConfig,witch_levels,mode
from pilot.audit import scan,sha
from pilot.receipts import matched
from pilot.wallet import read_wallet,completed,eligible,settle
from series import wilson
from journey import level,selected_tech,validate_step,load_run

class ConfigurationTests(unittest.TestCase):
    def test_presets(self):
        self.assertEqual(witch_levels('满级'),CAPS)
        self.assertEqual(witch_levels('none'),(0,)*12)
        self.assertEqual(witch_levels({'骨折免疫':4,'重组':1}),(0,0,0,0,0,4,0,1,0,0,0,0))
        for n in range(sum(CAPS)+1):
            self.assertEqual(sum(talents('auto','ice',n)),n)
    def test_fail_closed(self):
        for levels in ([1,2],[0]*13,{'重组':3},{'重组':True},{'重组':0,'reassemble':1},{'bad':2}):
            with self.assertRaises((TypeError,ValueError)):witch_levels(levels)
        for m in (11,-1,'dm19','-1'):
            with self.assertRaises(ValueError):mode(m)
    def test_mask(self):
        for dm,expected in zip(range(11),(0,2,3,4,5,6,7,8,9,11,12)):
            mask=allowed(dm)
            self.assertEqual(len(tech_names(mask)),expected)
            self.assertEqual(mask,choose_tech(tech_names(mask),dm))
        self.assertEqual(choose_tech(['头骨制造机','物品轮换装置'],6),9)
        self.assertEqual(choose_tech('none',10),0)
        with self.assertRaises(ValueError):choose_tech(4,1)
        with self.assertRaises(ValueError):choose_tech(4096,10)
    def test_wallet_inheritance(self):
        with tempfile.TemporaryDirectory() as td:
            directory=Path(td)
            initial=read_wallet('selected',work=directory)
            self.assertEqual(initial['unlocked'],['Item|RecoveryRoot'])
            self.assertEqual(read_wallet('new-player',work=directory),dict(previous=None,darkQuartz=0,unlocked=[]))
            (directory/'profiles').mkdir()
            data=dict(previous='play-01',darkQuartz=321,unlocked=['Item|RecoveryRoot'])
            path=directory/'profiles/selected.json'
            path.write_text(json.dumps(data))
            self.assertEqual(read_wallet('selected',work=directory),data)
            path.write_text(json.dumps(data|dict(darkQuartz=-1)))
            with self.assertRaises(ValueError):read_wallet('selected',work=directory)
            with self.assertRaises(ValueError):read_wallet('../other',work=directory)
    def test_earned_profile(self):
        item=json.loads((BASE/'研究/证据/默认档收入与解锁.json').read_bytes())
        value=0;obtained=set()
        for r in item['settlements']:
            self.assertEqual(r['before'],value)
            self.assertGreaterEqual(r['after'],0)
            self.assertGreater(r['frames'],0)
            obtained.update(r['additions'])
            value=r['after']
        p=json.loads((BASE/'models/selected.json').read_bytes())
        self.assertEqual((value,sorted(obtained)),(p['darkQuartz'],p['unlocked']))
    def test_budget_matches_build(self):
        for n in range(sum(CAPS)+1):
            for style in ['ghoul','alchemy','auto','pike']:
                p=talents('auto',style,n)
                self.assertEqual(sum(p),n)
                self.assertTrue(all(0<=q<=limit for q,limit in zip(p,CAPS)))
        self.assertNotEqual(talents('auto','ice',24),talents('auto','ghoul',24))
    def test_legal_start(self):
        for n in range(11):
            p=RunConfig(difficulty=n,traits='max',start='castle',skip_story=False).payload(87)
            self.assertEqual((p['start'],p['chapter'],p['clearedThrough'],p['wins'],p['clues'],p['rookie']),(0,0,n-1,n,0,False))
        with self.assertRaises(ValueError):RunConfig(difficulty='normal',cleared_through=8)
    def test_estimate(self):
        a,b=wilson(8,10)
        self.assertTrue(.49<a<.5 and .94<b<.95)
class CarryTests(unittest.TestCase):
    def test_played_history(self):
        with tempfile.TemporaryDirectory() as d:
            v=read_wallet('verified',work=Path(d))
        self.assertEqual(completed(v),[-1,10])
        self.assertEqual(eligible(2,v,False),1)
        self.assertEqual(eligible(2,v,True),10)
        self.assertEqual(allowed(2,eligible(2,v,True)),8191)
        self.assertEqual(choose_tech('all',2,'auto',10),8191)
        self.assertEqual(allowed(-1,10),0)
        self.assertEqual(eligible(10,{},True),9)
        self.assertEqual(eligible(0,{},True),-1)
    def test_no_win_from_challenge(self):
        prior=dict(darkQuartz=70,unlocked=[],previous=None)
        state=dict(frame=50,darkQuartz=200,unlocked=[],outcome='death')
        proof=dict(name='mock',valid=True,frames=50,mode=10,outcome='death',cleared=False,policy='1'*64)
        self.assertEqual(completed(settle(prior,state,proof)),[])
        proof.update(cleared=True,outcome='victory')
        state.update(outcome='victory')
        self.assertEqual(completed(settle(prior,state,proof)),[])
        proof['mirror_credit']=True
        self.assertEqual(completed(settle(prior,state,proof)),[10])
        with self.assertRaises(ValueError):settle(prior,state,proof|{'valid':False})
        with self.assertRaises(ValueError):settle(prior,state,proof|{'frames':51})
    def test_second_ledger(self):
        doc=json.loads((BASE/'研究/证据/通关档收入与解锁.json').read_bytes())
        balance=0;gear=set();won={}
        for r in doc['settlements']:
            self.assertEqual(balance,r['before']);balance=r['after'];gear.update(r['additions'])
            if r.get('victory'):won[str(r['dm'])]=r['run']
        self.assertEqual(balance,doc['result']['darkQuartz'])
        self.assertEqual(gear,set(doc['result']['unlocked']))
        self.assertEqual(won,{k:v['run'] for k,v in doc['result']['clears'].items()})
        self.assertEqual(doc['result'],json.loads((BASE/'models/verified.json').read_bytes()))
class JourneyTests(unittest.TestCase):
    def test_stage_order(self):
        good=lambda k:dict(difficulty=k,verified=True,outcome='victory',mirror_credit=k>=0,success=True)
        losing=dict(difficulty=0,verified=True,outcome='death',mirror_credit=False,success=False)
        self.assertEqual(level([]),-1)
        self.assertEqual(level([good(-1),losing,losing]),0)
        self.assertEqual(level([good(-1),losing,good(0),good(1)]),2)
        self.assertEqual(level([good(i) for i in range(-1,11)]),11)
        for invalid in [[good(0)],[good(-1),good(2)],[good(-1),good(0)|{'mirror_credit':False}],[good(-1)|{'verified':False}]]:
            with self.assertRaises(ValueError):level(invalid)
    def test_manual_tech_by_stage(self):
        plan={'6':9,'2':8191,'10':0}
        self.assertEqual(selected_tech(6,10,'auto',plan,'magic'),9)
        self.assertEqual(selected_tech(2,10,'auto',plan,'magic'),allowed(2))
        self.assertEqual(selected_tech(-1,10,'auto',plan,'magic'),0)
        self.assertEqual(selected_tech(10,10,'auto',plan,'magic'),0)
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(load_run('verified',base=Path(td))['steps'],[])
            with self.assertRaises(ValueError):load_run('../bad',base=Path(td))
    def test_reject_practice(self):
        request=RunConfig(difficulty='dm2',traits='max',start='castle',skip_story=False).payload(123)
        request['techMask']=allowed(2)
        data=dict(name='q',profile='q',kind='play',audited=True,inputs=12,policy='1'*64,status='death',request=request,style='magic',trace='2'*64,finished='',cleared=False)
        audit=dict(name='q',policy=data['policy'],valid=True,frames=12,outcome='death',mode=2,cleared=False,mirror_credit=False,ending_hp=0)
        self.assertFalse(validate_step(data,audit,'q',2)['success'])
        for bad in [data|{'kind':'probe'},data|{'practice':True},data|{'request':request|{'clearedThrough':10}},data|{'request':request|{'chapter':2}},data|{'request':request|{'techMask':8191}}]:
            with self.assertRaises(ValueError):validate_step(bad,audit,'q',2)
class ReceiptTests(unittest.TestCase):
    def test_observed_payment(self):
        old={'gold':1086,'hp':125,'quartz':246}
        cur={'gold':586,'hp':245,'unlocked':['Item|Test'],'darkQuartz':96}
        self.assertTrue(matched(old,'food',cur,dict(price=500)))
        self.assertFalse(matched(old,'food',cur,dict(price=501)))
        self.assertTrue(matched(old,'unlock Test',cur,dict(price=150)))
        self.assertFalse(matched(old,'unlock Other',cur,dict(price=150)))
        self.assertFalse(matched(old,'unlock Test',cur|dict(darkQuartz=0),dict(price=150)))
    def test_power_levels(self):
        before=dict(gold=20,hearts=6,upgrades=['Piety/1'])
        now=dict(gold=20,quartz=3,upgrades=['Piety/2'])
        self.assertTrue(matched(before,'dark power Piety',now,dict(price=3)))
        self.assertFalse(matched(before,'dark power Piety',now|dict(upgrades=['Piety/1']),dict(price=3)))
        self.assertFalse(matched(before,'dark power Piety',now|dict(quartz=6),dict(price=3)))
class EvidenceTests(unittest.TestCase):
    """Synthetic negative controls are discarded with the test temporary directory."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        p=self.p=Path(self.tmp.name)
        self.req=RunConfig(traits='max',skip_story=False).payload(123)
        base=dict(seed=123,traits=list(CAPS),frame=0,room=1,chapter='Chapter1',map='fixture',hp=150,maxHp=150,rookie=False,
             shield=0,gold=0,kills=0,items=[],difficulty=-1,bossKills=0,revives=0,unlocked=[],darkQuartz=0,skull='Skul',outcome='',sampled=1,held=0)
        self.base=base
        self.rows=[base,base|dict(frame=1,bossKills=1,deaths=['Boss|fixture|-1']),base|dict(frame=2,chapter='Chapter2',room=2,bossKills=1)]
        self.last=self.rows[-1]|dict(frame=3)
        self.files={'dummy':'fixture'}
        self.info=dict(name='test',files=self.files,status='limit',request=self.req,practice=False,kind='dev',isolated=True,version='v1.09.02.3a3',last=self.last,
            policy=hashlib.sha256(json.dumps(self.files,sort_keys=True).encode()).hexdigest(),safety=dict(save_unchanged=True,removed=True,game_exited=True),inputs=3)
        (p/'logs').mkdir()
        (p/'logs'/'fixture.log').write_text('\n'.join('[Load Stage] Chapter%d, stage %d index 0, nodeIndex 0'%(n,k) for n,k in [(1,0),(1,1),(1,2),(2,0)]))
        (p/'actions.bin').write_bytes(struct.pack('<iii',0,0,0))
        self.save()
    def tearDown(self):self.tmp.cleanup()
    def save(self):
        p=self.p
        for name,v in [('entry',self.base),('plan',self.info),('latest',self.last),('start',dict(darkQuartz=0,unlocked=[]))]:
            (p/(name+'.json')).write_text(json.dumps(v))
        with gzip.open(p/'states.jsonl.gz','wt') as f:
            for s in self.rows:f.write(json.dumps(s)+'\n')
        self.info.update(trace=sha(p/'states.jsonl.gz'),actions=sha(p/'actions.bin'))
    def test_no_partial_win(self):
        self.assertTrue(scan(self.p,self.info)['valid'])
        self.assertFalse(scan(self.p,self.info)['cleared'])
        self.info['status']='victory'
        self.assertFalse(scan(self.p,self.info)['valid'])
    def test_skip(self):
        self.rows[2]['chapter']='Chapter3';self.last['chapter']='Chapter3';self.save()
        self.assertIn('entered_chapter_order',scan(self.p,self.info)['violations'])
    def test_tamper(self):
        (self.p/'actions.bin').write_bytes(struct.pack('<iii',0,3,0))
        issues=scan(self.p,self.info)['violations']
        self.assertIn('invalid_key',issues);self.assertIn('trace_digest',issues)
    def test_unsafe(self):
        self.info['safety']['save_unchanged']=False
        self.assertFalse(scan(self.p,self.info)['valid'])
    def test_wrong_level(self):
        self.rows[2]['difficulty']=2;self.save()
        self.assertIn('difficulty_or_talents',scan(self.p,self.info)['violations'])
if __name__=='__main__':unittest.main()
