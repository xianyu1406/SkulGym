"""Supplementary full-visibility checks; keep original and ID-aligned counts separately."""
from __future__ import annotations
from engine_run import *
from fidelity import frame_stream,field_group,Trace,paired,tapetest
from contact_review import proof
from prefix_gate import IDMap,check_pair
from itertools import combinations,zip_longest

REVIEW=('heldperf_00','heldperf_11','heldperf_17','heldperf_21')

def prepare(source,label,until):
    e=envroot('SKUL_EVIDENCE');src=e/'work'/(slug(source)+'.json')
    m=read(src);base=read(e/'基准'/((slug(m['panel']))+'.panel.json'))
    must(m.get('blocks')and len(m['blocks'])==24 and len(base['cases'])==24,'registered panel')
    must(sha(here/'engine_run.py')==m['driver']and time.time()<until<=time.time()+86400,'version or time')
    new=[];labels={};blocks=[]
    for case in REVIEW:
        j=next(i for i,v in enumerate(m['blocks'])if v['case']==case)
        block=dict(m['blocks'][j]);block['frames']=min(2400,block['frames']);blocks.append(block)
        for i in range(4):
            job=m['jobs'][4*j+i].copy()
            name=slug(label+'_'+case[-2:]+block['order'][i])
            old=job[0];job[0]=name
            job[job.index('--frames')+1]=str(block['frames'])
            extra=job.index('--extra')+1;params=json.loads(job[extra])
            must(params.get('LAB_RANDOM')=='1' and params.get('LAB_CALLBACKS')=='1','observers')
            params.update(LAB_JSON='1',LAB_EVENTS='1')
            job[extra]=json.dumps(params,separators=(',',':'))
            new.append(job);labels[name]=old
    out={k:v for k,v in m.items()if k not in ('jobs','blocks','issued','until','code','purpose')}
    out.update(jobs=new,blocks=blocks,issued=stamp(),until=until,source=sha(src),labels=labels,code=sha(Path(__file__)),
         purpose='Separately measured full-state pre-decision snapshots and outcomes; never add JSON collection cost to the performance numerator.')
    save(e/'work'/(slug(label)+'.json'),out)
    print('FROZEN fields',label,len(blocks),len(new),sum(v['frames']for v in blocks)*4)

def pair(a,b):
    groups=field_group();mapping=IDMap();raw=Counter();semantic=Counter();onsets={};exact={};seen=set()
    by_domain=Counter();changing=set();relative=0;identical=0
    for i,(left,right) in enumerate(zip_longest(frame_stream(a),frame_stream(b))):
        if left is None or right is None:continue
        must(left['frame']==right['frame']==i,'out of sequence')
        if not i:x=left['unityFrame'];y=right['unityFrame'];start=left
        diff,remaining=check_pair(left,right,mapping,x,y)
        raw.update(diff);semantic.update(remaining)
        for k in diff:exact.setdefault(k,i)
        for k in remaining:onsets.setdefault(k,i)
        by_domain.update({groups.get(k,'other')for k in remaining})
        relative+=int(not remaining);identical+=int(not diff)
        for k,w in left.items():
            if w or right[k]:seen.add(k)
            if k not in changing and (w!=start[k]or right[k]!=start[k]):changing.add(k)
    common=min(a.num,b.num)+1
    summary=paired(a,b)
    must(summary['commands']['mask']['changed']==0 and summary['commands']['held']['changed']==0,'action delivery')
    return dict(common=common,unshared=abs(a.num-b.num),raw_equal=identical,mapped_equal=relative,first_by_field=onsets,first_raw=exact,
        counts_raw=raw,counts_mapped=semantic,domain_mismatch_ticks=by_domain,seen_nonempty=sorted(seen),varying=sorted(changing),
        issued=summary['commands'],core=summary['groups'],visible_end=summary['endpoint'],terminal_equal=summary['terminal_equal'],
        id_map_entries=len(mapping.a),id_map_changes=mapping.changed)
def review(key,tag):
    e=envroot('SKUL_EVIDENCE');manifest=e/'work'/(slug(key)+'.json')
    q=read(manifest)
    traces=[];pairs=[];observed=set();varied=set()
    for n,block in enumerate(q['blocks']):
        group={}
        for i,r in enumerate(block['order']):
            job=q['jobs'][n*4+i];d=e/'实验'/slug(job[0]);f=d/'slot01';t=Trace(f)
            safety=read(d/'safety.json')
            must(safety['no_clients']and safety['save_unchanged']and safety['original_binaries_unchanged']and not safety['faults'],'shutdown')
            c=tapetest(t,e/'实验'/block['source']/'slot01/actions.bin')
            must(not any(c[k]for k in ('held_errors','bind_errors','gaps','sensor_errors','unread','game_time_errors')),'clock')
            must(t.end['case']==block['case']and t.witness.exists()and proof(f)['complete'],'state coverage')
            count=0
            for tick,row in enumerate(frame_stream(t)):
                must(tick==row['frame']and len(row)==368,'full schema')
                count+=1
            must(count==t.num+1,'one before-state per input plus final')
            group[r]=t;traces.append(dict(tag=d.name,states=count,rows=t.num,digest=sha(t.witness),terminal=t.end['terminal']))
        for a,b in combinations(group,2):
            p=pair(group[a],group[b]);observed.update(p['seen_nonempty']);varied.update(p['varying'])
            pairs.append(dict(arm=a+'_'+b,case=block['case'],**p))
        print('PASS state group',block['case'],sum(t.num for t in group.values()))
    f=e/'核验'/slug(tag);f.mkdir()
    save(f/'witness.json',dict(launches=traces,domains=field_group(),visible=sorted(observed),changed_or_variable=sorted(varied),
         comparisons=pairs,protocol=sha(manifest),code=sha(Path(__file__)),input_ticks=sum(t['rows']for t in traces)))
    print('PASS all states and pairs',len(traces),len(pairs),len(observed),len(varied))
if __name__=='__main__':review(*sys.argv[1:3])
