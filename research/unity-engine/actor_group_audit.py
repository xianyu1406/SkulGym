"""Independent validation for parallel actors, including the first single comparison."""
from actor_groups import *
from actor_review import load_actor,inspect_updates
from actor_pairs import compare
from cohort_contract import Segment,combine
from staggered_boot import replay_window
from intake_alignment import verify
from evidence import readrows
from collections import defaultdict
import numpy as np
import gzip,csv

def events(file):
    with gzip.open(file,'rb')as stream:
        return hashlib.sha256(stream.read()).hexdigest()
def audit(tag,i):
    return inspect_group(i,*links(tag,i))
def inspect_group(i,d,e,p,s,r,g,book):
    k=r['label'];n=r['width'];h=e/'实验'/k
    v=read(book/(k+'.entry.json'));f=book/(k+'.json');rec=read(f)
    assets=read(h/'manifest.json');pre=read(h/'preflight.json');monitor=read(h/'safety.json');opt=assets['options']
    must(rec['study']==sha(p)==v['study']==assets['study']and not rec['code']and len(rec['members'])==5 and
       all(sha(h/key)==z for key,z in rec['members'].items())and assets['intake']==sha(book/(k+'.entry.json')),'dispatch')
    must(opt['tape']is None and opt['mode']=='auto'and opt['threads']==1 and opt['slots']==n and opt['frames']==r['work'] and
         assets['program']==s['sources']['program']and assets['case']==r['initial']and opt['case']==r['case'],'actor role')
    must(v['ok']and v['index']==i and v['guard']==pre['guard']==dataclasses.asdict(g)and
       pre['slots_requested']==n and pre['facts']['page_total']==v['page']and not pre['denied'] and
       v['disk']==needed_disk(r['work'],1,1,1) and len(v['windows'])>=2,'resource application')
    for w in v['windows'][-2:]:
        delta=[x['available']for x in w['points']]
        decisions=[allowance(g,t,[],n,EXTRA,v['disk'],e.drive[0])for t in w['points']]
        must(w['ok']and len(delta)==8 and max(delta)-min(delta)<=384 and w['checks']==decisions and not any(q['causes']for q in decisions)
              and all(a['page_total']==v['page']for a in w['points']),'historical capacity')
    fake=argparse.Namespace(guard=g,capacity=n,extra=EXTRA,disk_forecast=v['disk'],e=e,base_page=v['page'])
    check=replay_window(read(h/'launch-window.json'),n,dict(cap=r['depth'],gap=r['gap'],code=sha(here/'staggered_boot.py')))
    must(monitor['no_clients']and monitor['save_unchanged']and monitor['original_binaries_unchanged']and not monitor['faults']
        and monitor['resources']==sha(h/'resources.jsonl'),'shutdown')
    logs=list(readrows(h/'resources.jsonl'))
    must(all(not row['pressure']and not row['early']and row['page_total']==v['page']for row in logs),'watcher')
    high=max(y['peak_private']for z in logs for y in z['processes'].values())
    combined=max(sum(y['private']for y in z['processes'].values())for z in logs)
    must(high<g.ceiling,'high water')
    control='actor_jobs26b_01'if r['case']=='tree'else'actor_jobs26b_04'
    reference=e/'实验'/control/'slot01'
    source=read(e/'核验/actor_jobs26b_result.json')['rows'][1 if r['case']=='tree'else 4]
    must(source['workers']==1 and all(sha(reference/name)==x for name,x in source['measurement'].items()),'actor reference')
    base=load_actor(reference);sparse=events(reference/'states.jsonl.gz');raw=sha(reference/'actions.bin')
    expected=read(reference/'actor-config.json')
    groups=read(h/'timing.json');starts=[z['records'][0]['monotone_begin']for z in groups['records']]
    cpu=0.;samples=[];segments=[];lanes=[];peers=[]
    for j,entry in enumerate(groups['records'],1):
        slot=h/('slot%02d'%j);admitted=read(slot/'admission.json');place=read(slot/'placement.json')
        must(j==admitted['slot']==entry['slot'] and place['mode']==r['placement']and
              sorted(place['actual'])==cpus(s['topology'],r['placement'],j),'assignment')
        verify(admitted['paired'],g,lambda x,others:Pool.condition(fake,x,others))
        must(admitted['paired']['legacy']==Pool.condition(fake,admitted['sample'],admitted['peers'])and
             admitted['dll']==assets['program']and read(slot/'actor-config.json')==expected,'admitted software')
        peers.append(len(admitted['peers']))
        final=read(slot/'exit.json')
        must(not final['forced']and not final['code']and final['removed']and not final['error']and final['profile_same']and final['exited'],'unloaded')
        result=entry['records'][0];count=result['frames']
        final_state=read(slot/'e000/latest.json')
        must(all(final_state[x]==v for x,v in result['endpoint'].items()),'serialized summary')
        must(result==read(slot/'e000/result.json')and count==read(slot/'e000/latest.json')['frame'],'native result')
        with (slot/'callbacks-000.tsv').open(encoding='utf-8-sig')as stream:cb=list(csv.DictReader(stream,delimiter='\t'))
        must(len(cb)==1 and int(cb[0]['callbacks'])==int(cb[0]['frames'])==count and
             not any(int(cb[0][a])for a in ('missingOrMultiple','late','extra'))and
             int(cb[0]['maxGap'])<=1 and int(cb[0]['firstFailure'])==-1 and
             (slot/'actor.stop').read_text('utf-8-sig')==str(count)+' 0','callbacks')
        obs=load_actor(slot);m,hz,workers,labels=obs
        buttons=np.fromfile(slot/'actions.bin',dtype='<i4')
        must(len(buttons)==count and workers==1 and np.all(np.diff(m['unity'])==1),'gameplay')
        verified=inspect_updates(m,hz,buttons);delta=compare(base,obs)
        active=(m['scale']>0)&(m['blocked']==0)&(m['dialogue']==0)&(m['interacting']==0)&(m['enemyCount']>0)
        aligned=(not delta['core']['changes'] and count==r['work'] and result['terminal']=='budget'
           and sha(slot/'actions.bin')==raw and events(slot/'states.jsonl.gz')==sparse and verified['verified']
           and all(final_state[t]==source['progress'][t]for t in ['hp','damage','taken','kills','room','gold','bones','skull']))
        metrics=dict(slot=j,n=count,observed=int(active.sum()),frames=sha(slot/'actor.f64'),events=sha(slot/'states.jsonl.gz'),
            actions=sha(slot/'actions.bin'),cb=sha(slot/'callbacks-000.tsv'),fixed=verified['fixed_steps'],controls=verified['errors'],
            comparable=aligned,projection=delta,samples_with_forecasts=int((m['predictions1']>m['predictions0']).sum()),
            wall=result['wall'],cpu=result['process_cpu'],start=result['monotone_begin']-min(starts),
            end=result['monotone_end']-min(starts),terminal=result['terminal'])
        lanes.append(metrics);cpu+=metrics['cpu'];samples.append(np.diff(np.r_[0,m['end']])*1e6/hz)
        segments.append(Segment(j,metrics['start'],metrics['end'],count,int(active.sum()),result['terminal']))
    must(sorted(peers)==list(range(n)) and len(lanes)==n,'all clients')
    z=combine(segments,inclusive=groups['wall'],dispatch=rec['dispatch'],expected_width=n);values=np.concatenate(samples)
    return dict(label=k,receipt=sha(f),lanes=lanes,case=r['case'],width=n,applied=placement(n),launch=check,
        comparable=all(x['comparable']for x in lanes),frames=z['controls'],active=z['active'],inclusive=groups['wall'],dispatch=rec['dispatch'],
        rate=z['control_hz'],exposed_rate=z['combat_hz'],cold=z['inclusive_hz'],overlap=z['overlap'],cpu=cpu*10000/z['controls'],
        group_private=combined,peak=high,forecast=sum(t['samples_with_forecasts']for t in lanes),
        minima={k:min(t[k]for t in logs)for k in ('available','free','system_disk','gpu_free')},
        percentiles=dict(mean=float(np.mean(values)),p95=float(np.percentile(values,95)),p99=float(np.percentile(values,99))))

def summarize(tag):
    d,e,p,q,_,_,book=links(tag,0);rows=[]
    for i,s in enumerate(q['runs']):
        a=audit(tag,i)
        must(a==read(book/(s['label']+'.verified.json')),'repeat audit')
        rows.append(a)
    if q.get('recovery') is not None:
        from actor_recovery import certify
        rows=[certify(q,e),*rows]
    all_groups=list(rows)
    for k in q['previous']:all_groups+=read(e/'核验'/(k+'_players.json'))['groups']
    must(len(set(v['receipt']for v in all_groups))==len(all_groups),'duplicate amount')
    maximum=max(r['width']for r in rows);table={};effects=[]
    approved=all(r['comparable']for r in all_groups)
    for case in CASES:
        profiles={}
        for width in range(1,maximum+1):
            group=[t for t in all_groups if t['case']==case and t['width']==width]
            must(len(group)==2,'replications')
            controls=sum(t['frames']for t in group);total=sum(t['active']for t in group)
            profiles[width]=dict(active=controls/total,cold=controls/sum(t['inclusive']for t in group),
              exposed=sum(v['observed']for t in group for v in t['lanes'])/total,
              cpu=statistics.mean(t['cpu']for t in group),p99=statistics.mean(t['percentiles']['p99']for t in group),
              peak=max(t['peak']for t in group),peak_together=max(t['group_private']for t in group))
        table[case]=profiles
        effects.append({k:profiles[maximum][k]/profiles[maximum-1][k]for k in ('active','cpu','p99','cold')})
        print(case,maximum,profiles[maximum],effects[-1])
    go=approved and maximum<8 and max(x['active']for x in effects)>1.03 and min(x['active']for x in effects)>=.95 and max(max(x['cpu'],x['p99'])for x in effects)<=1.25
    save(e/'核验'/(slug(tag)+'_players.json'),dict(study=sha(p),scripts=scripts(),sources=references(),groups=rows,
       approved=approved,maximum=maximum,next_width=go,history=table,relative=effects,
       boundary='Independent local actors. No preinstalled masks and no reuse of measured runs to increase sample size. The reference trajectory cannot certify all hidden state, mixed saves, path reachability, natural victories or training throughput.'))
    print('QUALIFIED',approved,'next',go)
if __name__=='__main__':summarize(sys.argv[1])
