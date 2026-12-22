"""Recompute paired estimates on aggregate measurements, without stimulation of a game.

The export includes only the engineering descriptors, denominators, summary
statistics and per-pair distances. It cannot reconstruct a hidden world state.
"""
from __future__ import annotations
from pathlib import Path
from collections import Counter
from itertools import combinations
import math,statistics,sys,json
from block_review import interval
from confirm_review import effect

def require(test,why):
    if not test:raise ValueError(why)
def same(a,b):
    if isinstance(a,dict):
        return a.keys()==b.keys()and all(same(v,b[k])for k,v in a.items())
    if isinstance(a,list):
        return len(a)==len(b)and all(same(u,v)for u,v in zip(a,b))
    if type(a)in (float,int):return math.isclose(a,b,abs_tol=1e-12,rel_tol=1e-12)
    return a==b
def export(root,key,summary_name):
    from engine_run import read,sha
    p=root/'核验'/key
    proof=read(root/'核验'/(summary_name+'.json'))
    inputs=read(root/'work'/(key+'.json'))
    score=read(p/'summary.json');joint=read(p/'paired.json')
    conditions=read(root/'基准'/(inputs['panel']+'.panel.json'))
    require(proof['configuration']==sha(root/'基准/basis01.selection.json')and score['protocol']==proof['protocol']==sha(root/'work'/(key+'.json')),'receipt')
    slim=[{k:v[k]for k in ('label','role','scene','chapter','level','talent_sum','tech_bits','input_budget',
            'inputs','terminal','callbacks','sim_s','rate','active_s','warm_start_s','reset_s','cpu_s','cold_s','supervisor_s',
            'physical','errors','not_in_rpc_s','peak_private','caller_visible','sentinels')} for v in proof['rows']]
    records=[{k:v[k]for k in ('tag','case','arm','frames','terminal','measure')}for v in joint['items']]
    meta={v['case']:dict(source_frames=v['frames'],roles=v['order'],level=conditions['cases'][v['case']]['request']['difficulty'])for v in inputs['blocks']}
    return dict(scope='24 sealed input conditions; no win-rate study or deployment authorization',key=key,design=meta,
       source_hashes={name:sha(p/name)for name in ['paired.json','summary.json']},configuration=proof['configuration'],
       study=score,rows=records,comparisons=joint['pairs'],blocks=joint['blocks'],timing=slim,independent=proof['summary'])
def verify(blob):
    p=blob['study'];meta=blob['design'];data=blob['rows'];groups=blob['comparisons']
    require(len(meta)==len(groups)==len(blob['blocks'])==p['cases']==24,'enrollment')
    require(p['launches']==len(data)==len(blob['timing'])==96,'launches')
    require(len({v['tag']for v in data})==96 and len({v['label']for v in blob['timing']})==96,'reused launches')
    require(Counter(v['level']for v in meta.values())==Counter({n:2 for n in range(-1,11)}),'levels')
    require(sum(v['frames']for v in data)==p['frames'],'managed extent')
    short=0;ratios=[]
    for j,z in enumerate(blob['blocks']):
        key=z['case'];q=meta[key];a=[v for v in data if v['case']==key]
        roles={v['arm']:v for v in a}
        require(len(a)==4 and q['roles']==[v['arm']for v in a]and set(roles)=={'a1','a2','b1','b2'},'four-launch block')
        require(z['common']==min(v['frames']for v in a)>0 and max(v['frames']for v in a)<=q['source_frames']==z['budget'],'prefix')
        short+=int(z['common']<z['budget'])
        for name,role1,role2 in [('aa','a1','a2'),('bb','b1','b2'),('a1b1','a1','b1'),('a2b2','a2','b2'),('a1b2','a1','b2'),('a2b1','a2','b1')]:
            left=roles[role1];right=roles[role2]
            pair=groups[j][name]
            require(pair['common']==min(left['frames'],right['frames']) and
                same(pair['coverage'],pair['common']/max(left['frames'],right['frames'])),'matched lengths')
            require(pair['terminal_disagreement']==(left['terminal']!=right['terminal']),'outcome mismatch')
        estimates={}
        for k in z['ratio']:
            values={arm:roles[arm]['measure'][k]for arm in roles}
            require(all(v>0 for v in values.values()),'finite cost metrics')
            ratio=math.sqrt((values['b1']*values['b2'])/(values['a1']*values['a2']))
            require(same(ratio,z['ratio'][k]),'ratio '+k)
            estimates[k]=z['ratio'][k]
        ratios.append(estimates)
    require(short==p['early'],'censored counts')
    for k,v in p['ratios'].items():require(same(interval([q[k]for q in ratios]),v),'paired intervals '+k)
    for k,v in p['drift'].items():require(same(v,effect(groups,k)),'between vs within '+k)
    rows={v['label']:v for v in blob['timing']}
    for m in data:
        r=rows[m['tag']]
        require(r['role']==m['arm']and r['inputs']==m['frames']==r['callbacks']and m['terminal']==r['terminal'],'second read')
        require(r['level']==meta[m['case']]['level']and r['input_budget']==meta[m['case']]['source_frames'],'scene and duration')
        for field,calc in [('active',r['inputs']/r['active_s']),('cold',r['inputs']/r['cold_s']),('logic',r['sim_s']/r['active_s']),
            ('mean',1e6*r['active_s']/r['inputs']),('cpu',r['cpu_s']*10000/r['inputs']),('private',r['peak_private'])]:
            require(same(m['measure'][field],calc),'metric '+field)
    for role in ('a','b'):
        arm=[r for r in rows.values()if r['role'][0]==role]
        s=blob['independent'][role];total=lambda k:sum(v[k]for v in arm)
        require(len(arm)==48 and {m['talent_sum']for m in arm}=={0,72},'allocation')
        require(Counter(v['terminal']for v in arm)==p['term'][role]==s['endpoints'],'all outcomes')
        require(total('inputs')==total('callbacks')==s['inputs'] and total('physical')==s['physical'],'actual callbacks')
        require([r['label'] for r in arm if r['errors']]==s['alerts'],'incidents')
        require(same(total('inputs')/total('active_s'),s['weighted_active'])and same(total('inputs')/total('cold_s'),s['weighted_cold']),'weighted')
        for k,x in p['medians'][role].items():
            require(same(statistics.median(v['measure'][k]for v in data if v['arm'][0]==role),x),'median '+k)
    print('PASS 12 difficulty levels, 24 input tapes, 96 launches, 144 comparisons, all outcomes and uncertainties',p['frames'])
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='collect':
        from engine_run import envroot,save
        root=envroot('SKUL_EVIDENCE')
        q=export(root,'fresh_main01','heldchecks01')
        verify(q);save(root/'核验/held-conditions.json',q)
    else:verify(json.loads((Path(__file__).parent/'data/held-conditions.json').read_bytes()))
