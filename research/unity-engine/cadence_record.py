"""Retain aborted and pressure-flagged cells explicitly in the descriptive comparison.
Restore the launch-to-source join after a preflight denial. Never approve a run with
a pressure sample. Primary strict protocol remains intact and independently callable.
"""
from engine_run import *
from cadence_panel import options,N,launch
from cadence_continuation import check_version,verify_integrity
from cadence_review import aggregate,block,compare_pair
from delivery_audit import account
from contact_review import proof
from key_review import ALL,compare
from transition_review import intervals
from service_review import service
from time_review import Trace,table,tapetest
from itertools import combinations
from collections import defaultdict,Counter
import numpy as np,csv

def describe_run(e,job,arm,condition,source):
    name=job[0];p=e/'实验'/slug(name);h=p/'slot01'
    q,records=service(p)
    t=Trace(h);n=t.num
    must(q['callback_count']==n and q['slots']==q['episodes']==1 and t.spec['case']==condition,'protocol')
    must(t.spec['options']['extra']==options(arm),'settings')
    must(proof(h)['complete']and not q['sentinels']['query_faults'],'callback or query')
    limit=t.spec['options']['frames']
    must(n<=limit<=N and (n==limit or t.end['terminal']!='budget'),'unexplained extent')
    action=tapetest(t,source)
    reads=account(h/'meter-000.f64')
    must(reads['n']==n and not(set(reads['errors'])-{'pressed','released'}),'original key audit')
    entry=read(t.folder/'entry.json')
    z=lambda k:t(k).astype('i4')
    raw=compare(z('held'),z('pressed'),z('released'),int(entry['held']),z('inputClear'),z('inputBefore'),z('inputLast'))
    keys={k:int(a.sum())for k,a in raw.items()}
    keys['binding_extra']=int(np.count_nonzero((z('inputTime')!=z('unity'))|(z('inputSeen')!=ALL)|(z('inputEnabled')!=ALL)|(z('inputDuplicate')!=0)))
    for k in ['pressed','released']:must(keys['raw_'+k]==reads['errors'].get(k,0),'key counts')
    unresolved=sum(v for k,v in keys.items()if not k.startswith('raw_'))
    timing=table(h/'time-000.tsv');d=table(h/'domain-000.tsv')
    must(str(timing['paced']).lower()==str(arm=='pace').lower()and d['managed']==(0 if arm=='pace'else 83),'pacing')
    file=h/'transitions-000.tsv'
    info=intervals(file,t)
    by=defaultdict(list)
    with file.open(encoding='utf-8-sig')as stream:
        for r in csv.DictReader(stream,delimiter='\t'):
            by[r['flags']].append((int(r['until'])-int(r['from']),int(r['wait'])/int(r['frequency'])))
    detail={k:dict(n=len(v),frames=sum(p[0]for p in v),lengths=[p[0]for p in v],wait=sum(p[1]for p in v))for k,v in by.items()}
    def moment(mask):
        w=np.flatnonzero(mask)
        if not len(w):return None
        i=int(w[0]);return dict(index=i,wall=float((t('endstamp')[i]-t('stamp')[0])/t.frequency),
          scaled=float(t('delta')[:i+1].sum()),physics=int((t('fixedNext')-t('fixed'))[:i+1].sum()),
          paused=int((t('speed')[:i+1]==0).sum()))
    episode=dict(tag=name,arm=arm,case=q['case'],n=n,mode=t.end['mode'],terminal=t.end['terminal'],
        first_room2=moment(z('roomNext')>=2),first_room3=moment(z('roomNext')>=3),enemy=moment(z('enemy')>0),
        progression=int(t.latest['room']),last_chapter=t.latest['chapter'],events=detail,delay=info['delay_s'],clock=timing,
        flags=info['phase_ticks'],keys=keys,independent_check=reads['complete'],unresolved=unresolved,
        speed=q['effective_active_hz'],inclusive=q['inclusive_hz'],game_speed=q['logic_speed'],reset=q['reset_s']['mean'],
        active_cpu=q['active_cpu_10k'],private=q['resources']['peak_private']['1'],observed=q['resources']['minimum'],
        p99=q['pacing_us']['p99'],elapsed=t.end['wall'],input_hash=sha(source),suggestions_changed=action['proposed_diff'],
        exposure=int((z('enemy')>0).sum()),before=hashlib.sha256(struct.pack('<4i',*[int(t('random'+a)[0])for a in 'ABCD'])).hexdigest(),
        projection={k:t.latest[k]for k in ['room','hp','gold','damage','taken','kills','chapter','skull']},
        reserve_pressure=q['resources']['pressure'],status='quarantined'if q['resources']['pressure']or unresolved else 'observed')
    return episode,t

def record(key,label):
    e=envroot('SKUL_EVIDENCE');src=e/'work'/(slug(key)+'.json');p=read(src)
    panel=check_version(e,p);verify_integrity(e,key,p)
    replay='roles'in p
    if replay:must(sha(e/'work'/(slug(p['capture_name'])+'.json'))==p['capture'],'input provenance')
    rows={};pairs={};by={};exclusions=[];lookup={}
    for g in panel['groups']:
        c=g['case'];assigned=[q for q in p['jobs']if q[q.index('--case')+1]==c]
        expected=g['sequence']if replay else ['pace']
        origin=p['sources'][c]if replay else assigned[0][0]
        tape=origin+'/slot01/sample-000/actions.bin';path=e/'实验'/tape;lookup[c]=origin
        readings={};block_rows=[]
        for cmd,arm in zip(assigned,expected,strict=True):
            name=cmd[0]
            correct=launch(name,p['panel'],c,arm,'@runs/'+tape if replay else None)
            if replay:
                must(sha(path)==p['input_sha'][name]and p['roles'][name]==arm,'registered actions')
                correct[correct.index('--frames')+1]=str(path.stat().st_size//4)
            must(cmd==correct,'dispatch differs')
            r,t=describe_run(e,cmd,arm,panel['cases'][c],path)
            rows[name]=r;readings[name]=t;block_rows.append(r)
        for a,b in combinations(readings,2):pairs[a+'~'+b]=compare_pair(readings[a],readings[b])
        if any(q['status']!='observed'for q in block_rows):exclusions.append(c)
        if replay:by[c]=block(block_rows,pairs)
        print(c,[round(v['speed'],1)for v in block_rows],[(v['first_room2']or{}).get('index')for v in block_rows],
             [v['reserve_pressure']for v in block_rows])
    output=e/'核验'/slug(label);output.mkdir()
    result=aggregate(by)if by else {}
    controls={k:v for k,v in by.items()if k not in exclusions}
    reference=aggregate(controls)if controls else {}
    data=dict(study=sha(src),program=sha(Path(__file__)),runs=rows,source_by_case=lookup,
           contrasts=pairs,per_start=by,quarantine=exclusions,result=result,
           sensitivity_complete_starts=reference,formal_use=False,
           primary_result='not_qualified'if exclusions else 'complete_assigned_inputs',
           limits='Retain all observed starts in the descriptive calculation. Reserve pressure blocks deployment. Sensitivity excludes entire affected starts and cannot replace the original.')
    save(output/'audit.json',data)
    print('RECORDED',len(rows),sum(v['n']for v in rows.values()),data['primary_result'],exclusions)
    if exclusions:raise SystemExit(2)
if __name__=='__main__':record(*sys.argv[1:3])
