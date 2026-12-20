"""Broader state tests on a staged or released source tree. No game client is launched."""
from __future__ import annotations
from pathlib import Path
import json,hashlib,itertools,sys,unittest,copy,random
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from pilot.career import opening,review_opening,collection_summary,packs,roster,choices
from pilot.config import CAPS,RunConfig
from pilot.talent_matrix import covering,expansion,assignments,validate_modes,legal
from pilot.options import choose_tech,allowed
from pilot.goals import Quest,route
from pilot.wallet import settle
class Controls(unittest.TestCase):
    def test_orthogonal_and_prerequisite(self):
        vectors=list(covering())
        self.assertEqual(len(vectors),121)
        for i,j in itertools.combinations(range(12),2):
            self.assertEqual({(q[i],q[j])for q in vectors},set(itertools.product(range(CAPS[i]+1),range(CAPS[j]+1))))
        rows=[v for group in expansion() for v in group]
        self.assertEqual(len(set(rows)),120)
        self.assertTrue(all(legal(q) and 0<sum(q)<sum(CAPS)for q in rows))
    def test_native_cap_and_fixed_schedule(self):
        for dm in range(-1,11):
            name='normal'if dm<0 else 'dm'+str(dm)
            mask=choose_tech('auto',dm)
            self.assertEqual(mask,allowed(dm))
            self.assertEqual(mask.bit_count(),[0,0,2,3,4,5,6,7,8,9,11,12][dm+1])
            with self.assertRaises(ValueError):choose_tech(1<<12,dm)
            for q in [(0,)*12,CAPS,*expansion()[dm+1]]:
                info=RunConfig(difficulty=name,start='castle',traits=q).payload(100123)
                self.assertEqual(info['traits'],list(q))
                self.assertEqual(info['difficulty'],dm)
                self.assertFalse(info['rookie'])
                if dm>=0:self.assertEqual(info['clearedThrough'],dm-1)
            rows=[dict(mode=name,style='auto',motion='search',risk='on',tech='auto',avoid='forecast',limit=1000000,unlocks='curated',traits=v)for v in assignments(dm)]
            validate_modes(rows,dm,'varied-v1')
            with self.assertRaises(ValueError):validate_modes(rows,dm,'fixed')
            with self.assertRaises(ValueError):validate_modes(rows[::-1],dm,'varied-v1')
            fixed=[dict(r,traits='none')for r in rows]
            validate_modes(fixed,dm,'fixed')
            fixed[1]['tech']='none'
            with self.assertRaises(ValueError):validate_modes(fixed,dm,'fixed')
    def test_waiting_for_later_levels(self):
        cap=(1,)*12
        for allowance in (0,200,4000):
            for points in (cap,CAPS,(0,)*12):
                for available in (0,200,800,1400,6000,21000):
                    history={'episodes':2,'income':available+800,'levels':[0]*12,'spent':0,'offers':{}}
                    wallet={'darkQuartz':available,'development':history,'unlocked':[],'previous':'simulated'}
                    start,v,plan=opening(wallet,'earned',points,-1,'auto',limit=allowance)
                    self.assertLessEqual(plan['price'],min(available,allowance));self.assertTrue(legal(v))
                    self.assertEqual(start['darkQuartz']+plan['price'],available)
                    self.assertTrue(all(a<=b for a,b in zip(v,points)))
    def test_awards_must_follow_both_deaths_and_credit(self):
        initial={'difficulty':3,'clues':0,'hiddenClear':-1,'emperorCleared':False}
        flags=Quest(initial)
        def row(frame,who='',level=-1,royal=False):
            return dict(chapter='HardmodeChapter6',room=72,map='synthetic',frame=frame,clues=63,hiddenSeen=True,hiddenDoor=True,hiddenClear=level,
                        emperorCleared=royal,enemyNames=[who] if who else [],deaths=['Boss|'+who+'|0']if who else [])
        for i in range(6):flags.sample(dict(frame=i+1,chapter='HardmodeChapter1',map='synthetic',room=i+1,clues=(1<<(i+1))-1))
        flags.sample(row(100,'DarkSkul1'));flags.sample(row(200,'DarkSkul2'))
        self.assertFalse(flags.receipt('dark',True,False,True)['goal_met'])
        flags.sample(row(201,level=3))
        self.assertTrue(flags.receipt('dark',True,False,True)['goal_met'])
        self.assertFalse(flags.receipt('secret',True,True,True)['goal_met'])
        flags.sample(row(250,'Alexander1',3))
        flags.sample(row(260,'Alexander2_Right',3))
        self.assertFalse(flags.receipt('secret',True,True,True)['goal_met'])
        flags.sample(row(279,'Alexander2_Heart',3));flags.sample(row(399,'',3,True))
        self.assertFalse(flags.receipt('secret',True,False,True)['goal_met'])
        self.assertTrue(flags.receipt('secret',True,True,True)['goal_met'])
        self.assertFalse(flags.receipt('secret',False,True,True)['goal_met'])
        self.assertFalse(flags.receipt('secret',True,True,False)['goal_met'])
        self.assertEqual([route(a,b)for a,b in itertools.product((False,True),repeat=2)],['mirror','emperor','dark','secret'])
    def test_entitled_bundles(self):
        entries,groups=packs()
        self.assertEqual(len(roster()),47);self.assertEqual(len(entries),25);self.assertEqual(len(groups),5)
        self.assertEqual(set(sum(groups.values(),[])),set(entries))
        base={'unlocked':[]}
        self.assertEqual(collection_summary(base)['all_eligible'],47)
        enabled=dict(base,availablePacks=list(entries))
        self.assertEqual(collection_summary(enabled)['all_eligible'],72)
        self.assertEqual(collection_summary(enabled,mythology='off')['all_eligible'],47)
        for group in groups.values():
            for name in group:
                summary=collection_summary(enabled,excluded=[name.split('|')[1]])
                self.assertEqual(summary['all_eligible'],67)
                self.assertFalse(set(group)&set(summary['pack_missing']))
        with self.assertRaises(ValueError):choices(['Weapon|Thor'],roster())
    def test_legacy_receipt_and_input_mutation(self):
        start={'darkQuartz':1300,'development':{'episodes':1,'spent':0,'income':1300,'levels':[0]*12,'offers':{}},'unlocked':[],'previous':'simulated'}
        for version in (1,2):
            active,v,report=opening(start,'earned',CAPS,-1,'auto',strategy=version)
            req=RunConfig(difficulty='normal',start='castle',traits=v).payload(701)
            req['techMask']=0
            info=dict(before_profile=start,request=req,style='auto',career=report)
            self.assertTrue(review_opening(info,active))
            q=copy.deepcopy(active);q['darkQuartz']+=1;self.assertFalse(review_opening(info,q))
            req['traits']=[0]*12;self.assertFalse(review_opening(info,active))
if __name__=='__main__':unittest.main()
