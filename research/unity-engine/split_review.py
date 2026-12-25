"""Count checked, unobserved and failed lookups separately, before any speed comparison."""
from engine_run import *
from time_review import Trace
from service_review import service
from split_query import params
from verify_queries import pooled,typed
from key_review import compare,ALL
from confirm_review import summarized,effect
from block_review import interval
from session_health import lane
from fidelity import tapetest
from collections import Counter,defaultdict
import numpy as np

def delivery(t):
    def a(k):return t(k).astype('<i4')
    origin=read(t.folder/'entry.json')
    d=compare(a('held'),a('pressed'),a('released'),int(origin['held']),a('inputClear'),a('inputBefore'),a('inputLast'))
    d.update(missing=a('inputSeen')!=ALL,disabled=a('inputEnabled')!=ALL,repeat=a('inputDuplicate')!=0,
        wrong_frame=a('inputTime')!=a('unity'),double_without_press=(a('inputDouble')&~a('pressed'))!=0)
    return {k:int(np.sum(v))for k,v in d.items()}
def admit(rows):
    return bool(len(rows)==7 and all(v['condition']=='native_checks'and v['pool']['sampled']>0 and
           v['typed']['sampled']>0 and v['pool']['used']==v['typed']['used']==0 and not v['issues']for v in rows))
def check(q,p):
    e=envroot('SKUL_EVIDENCE');f=e/'实验'/slug(q[0]);a=f/'slot01';t=Trace(a)
    mode=p['roles'][q[0]];o=t.spec['options'];build=q[q.index('--build')+1]
    must(o['extra']==params(mode)and o['build']==build and o['slots']==o['repeats']==o['threads']==1,'treatment identity')
    must(o['case']==q[q.index('--case')+1]and o['frames']==int(q[q.index('--frames')+1]),'assignment')
    s,_=service(f)
    must(s['programs']==[p['versions'][build]]and s['callback_count']==s['controlled_inputs']==t.num,'program identity')
    log=lane(a,1,False)
    r=delivery(t);hits=typed(a,0);pool=pooled(a,0)
    issues=Counter()
    for k,n in r.items():
        if not k.startswith('raw_')and n:issues[k]+=n
    if mode!='typed':must(pool and pool['total']['mode']==o['extra']['LAB_INDEX'],'absent pool audit')
    else:must(not pool,'unexpected pool')
    must(hits and hits['total']['mode']==o['extra']['LAB_QUERY'],'typed audit')
    if mode=='native_checks':
        must(o['mode']=='auto'and not t.facts()['checks']['proposed_diff'],'autonomous control')
        if hits['total']['used']or pool['total']['used']:issues['unaudited']+=1
        # Direct chapter starts have no Castle line. There is only one segment per log.
        type_error=any('NpcConversationBody'in r['owner']and r['kind'].endswith('IndexOutOfRangeException')for r in log['events'])
        if log['metrics']['stalled']or type_error or (t.spec['case']['type']=='castle'and not log['attributed']):issues['progress']+=1
    else:
        must(o['mode']=='full','replay')
        raw=q[q.index('--tape')+1];must(raw.startswith('@runs/'),'fixed input')
        tape=e/'实验'/raw[6:];must(p['input_sha'][q[0]]==sha(tape),'input digest')
        tapetest(t,tape)
    for key,area in [('pool',pool),('typed',hits)]:
        if area and area['total']['faults']:issues[key+'_disagreements']+=area['total']['faults']
    if s['resources']['pressure']:issues['pressure']+=s['resources']['pressure']
    return dict(label=f.name,condition=mode,case=o['case'],inputs=t.num,active=s['effective_active_hz'],inclusive=s['inclusive_hz'],
        cpu=s['active_cpu_10k'],private=s['resources']['sum_private_peak_observed'],p95=s['pacing_us']['p95'],p99=s['pacing_us']['p99'],
        refresh=float(t('refresh').mean()),observe=float(t('observe').mean()),scaled=s['logic_speed'],terminal=t.end['terminal'],
        chapter=t.latest['chapter'],room=t.latest['room'],controls=r,issues=issues,events=log['types'],log=log['version'],
        typed=hits['total'],pool=pool['total']if pool else{},pool_resets=pool['checks'].get('reset',0)if pool else 0,
        types=hits['by_type'],meter=sha(a/'meter-000.f64')),t
def summarise(rows):
    by=defaultdict(Counter)
    for r in rows:
        z=by[r['condition']];z['runs']+=1;z['inputs']+=r['inputs'];z['pool_resets']+=r['pool_resets']
        z[r['terminal']]+=1;z['issues']+=int(bool(r['issues']))
        for k in ['typed','pool']:
            z.update({k+'_'+name:r[k].get(name,0)for name in ('faults','sampled','used','nativeAfter')})
        z['raw_edges']+=r['controls']['raw_pressed']+r['controls']['raw_released']
    return by
def prefix(t,n):
    return n*t.frequency/float(t('endstamp')[n-1]-t('stamp')[0])
def group(rows,tapes):
    n=min(t.num for t in tapes.values())
    for k,t in tapes.items():rows[k]['common_rate']=prefix(t,n)
    keys=('common_rate','active','inclusive','cpu','private','p95','p99','observe','refresh','scaled')
    ratios={k:math.sqrt(rows['b1'][k]*rows['b2'][k]/(rows['a1'][k]*rows['a2'][k]))for k in keys}
    scores={}
    for code,x,y in [('aa','a1','a2'),('bb','b1','b2'),('a1b1','a1','b1'),('a2b2','a2','b2'),('a1b2','a1','b2'),('a2b1','a2','b1')]:
        scores[code]=summarized(tapes[x],tapes[y])
    return dict(case=rows['a1']['case'],inputs=n,ratios=ratios,drift=scores,qualified=all(not r['issues']for r in rows.values()))
def pool_blocks(values):
    if not values:return None
    r={k:interval([item['ratios'][k]for item in values])for k in values[0]['ratios']}
    d={k:effect([item['drift']for item in values],k)for k in ('observable_drift','position','combat','health','random','physics','inventory','terminal_disagreement','endpoint_disagreements')}
    return dict(n=len(values),ratios=r,drift=d)
def review(tag,name):
    e=envroot('SKUL_EVIDENCE');u=e/'work'/(slug(tag)+'.json');p=read(u)
    must(all(sha(here/k)==v for k,v in p['audit'].items())and sha(u)==read(e/'work'/(tag+'-receipts')/'protocol.json')['protocol'],'registration')
    seq=p['jobs'];rows=[];study={};blocks=[]
    for j,cmd in enumerate(seq):
        receipt=read(e/'work'/(tag+'-receipts')/(cmd[0]+'.json'))
        must(receipt['exit']==0 and all(sha(e/'实验'/cmd[0]/k)==v for k,v in receipt['hashes'].items()),'receipt')
        r,t=check(cmd,p);rows.append(r)
        if 'experiment_blocks'in p:
            arm=p['experiment_blocks'][j//4]
            if not j%4:observed={};raw={};number=Counter()
            must(arm['sequence'][j%4]==r['condition']and arm['case']==r['case'],'block')
            k='a'if r['condition']=='typed'else'b';number[k]+=1;key=k+str(number[k])
            observed[key]=r;raw[key]=t
            if j%4==3:
                g=group(observed,raw);blocks.append(g)
                print('BLOCK',len(blocks),g['case'],round(g['ratios']['common_rate'],4),g['qualified'])
        else:print(cmd[0],r['case'],r['inputs'],r['terminal'],r['typed'],r['pool'],dict(r['issues']),flush=True)
    if blocks:
        must(len(blocks)==24,'coverage')
        study=dict(blocks=blocks,all_cases=pool_blocks(blocks),no_flags=pool_blocks([v for v in blocks if v['qualified']]))
        print('RATIOS',{k:round(v['estimate'],4)for k,v in study['all_cases']['ratios'].items()})
    data=dict(rows=rows,mode='paired'if blocks else 'native_checks',source=sha(Path(__file__)),design=sha(u),
              program=next(iter(p['versions'].values())),totals=summarise(rows),eligible_for_speed_trial=admit(rows),
              status='diagnostic only, no approval for training',**study)
    save(e/'核验'/(slug(name)+'.json'),data)
    print('AUDIT',dict(data['totals']),'speed trial allowed',data['eligible_for_speed_trial'])
    if not blocks and not data['eligible_for_speed_trial']:raise SystemExit(2)
if __name__=='__main__':review(*sys.argv[1:3])
