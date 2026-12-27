"""Bind nested operation and AI owner identity to a validated coroutine observation stage."""
from resume_probe import (inject as base, source as parent, rows_for, inspect_one, clock, parse,
       projection,mismatch,draws,build,after,before,rewrite)
from owner_compare import organize,compare
from engine_run import *
from collections import defaultdict
from itertools import combinations
import csv,struct

def extend(folder):
    base(folder)
    def instrument(s):
        s=after(s,'thread=Thread.CurrentThread.ManagedThreadId;','TaskOwners.Open(dir);')
        s=after(s,'seq[depth]=calls++;','TaskOwners.Begin(__0,stamp,depth,seq[depth]);')
        s=before(s,'            depth--;names[depth]=null;','            TaskOwners.End(depth-1);\n')
        return after(s,'enabled=running=false;','TaskOwners.Close();')
    rewrite(folder/'src/ResumeTrace.cs',instrument)
    shutil.copyfile(here/'support/TaskOwners.cs.in',folder/'src/TaskOwners.cs')
def source():
    e=envroot('SKUL_EVIDENCE');records=parent();proof={}
    for i,key in enumerate(('task_probe27','task_follow27')):
        f=e/'核验'/(key+'_resume.json');v=read(f)
        must(v['origin']==records and v['reliable']and all(t['classification']['kind']=='covered change'
             for t in v['pairs']if t['case']=='late')and len(v['runs'])==(6 if i else 2),'first-stage origin')
        proof[key]=sha(f)
    return dict(previous=records,proof=proof,plan=sha(next((e.parent/'小骨实战/原版加速与自主玩家26').glob('47-*.md'))),
          code={f:sha(here/f)for f in ('owner_probe.py','owner_compare.py','support/TaskOwners.cs.in')})
def create(tag):
    variants=('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','GeometryTrial.cs','LoopProbe.cs','RandomEdges.cs',
              'ResumeTrace.cs','TaskOwners.cs')
    folder=build(tag,extend,variants,source())
    old=read(folder.parent/'active_tasks27c/manifest.json')['sources']
    v=read(folder/'manifest.json')['sources']
    must(set(old)<=set(v)and sorted(k for k,a in v.items()if old.get(k)!=a)==['ResumeTrace.cs','TaskOwners.cs'],'scope')
    print(sha(folder/'bin/SkulGym.dll'))
def roster(name,app,prior):
    rows=rows_for(name,app,prior is not None)
    for row in rows:
        j=row.index('--extra')+1
        row[j]=json.dumps(json.loads(row[j])|dict(LAB_TASK_OWNER='record'),separators=(',',':'))
    return rows
def plan(name,app,until,previous=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');v=source();prior=None;h=d/'builds'/slug(app)
    m=read(h/'engine-only.json')
    must(m['extension']==v and m['program']==sha(h/'bin/SkulGym.dll')and time.time()<until<=time.time()+86400,'setup')
    if previous:
        f=e/'核验'/(slug(previous)+'_owner.json');x=read(f)
        must(x['condition']==v and x['authorized']and x['reference']is None and len(x['runs'])==2 and x['program']==m['program'],'pilot')
        prior=dict(tag=previous,proof=sha(f))
    jobs=roster(slug(name),app,prior)
    save(e/'work'/(name+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
       capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={app:m['program']},condition=v,
       previous=prior,jobs=jobs))
    print('ENROLLED',len(jobs))
def verify_study(tag):
    from prefix_phases import locked
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');s=read(f);app,=s['versions'];q=locked()
    must(s['condition']==source()and s['jobs']==roster(tag,app,s['previous'])and
         all(sha(e/'实验/prefix_source27_inputs'/(k+'.bin'))==v['prefix']for k,v in q['reference'].items()),'scope')
    if s['previous']:
        base=s['previous'];p=e/'核验'/(slug(base['tag'])+'_owner.json')
        must(sha(p)==base['proof']and read(p)['authorized'],'check')
    return e,f,s,app
def decode(slot,n,audit):
    h=slot/'owner.bin';labels=slot/'owner-labels.tsv';log=slot/'owner.count'
    with labels.open(encoding='utf-8-sig')as f:names={int(t['code']):t['key']for t in csv.DictReader(f,delimiter='\t')}
    names[0]='';counts=[v['invocations']for v in audit['marks']]
    def rows():
        for rec in struct.iter_unpack('<10i4f',h.read_bytes()):
            yield (*rec[:7],names[rec[7]],*rec[8:])
    state=organize(rows(),n,counts);q=state['summary'];left,right,errors=map(int,log.read_text().split())
    must(left==q['before']==right==q['after']and h.stat().st_size==112*left,'frame data')
    affected=0
    for b in audit['actions']:
        typ=next((i for i,kind in enumerate(('Behaviours.Idle+','Attacks.ActionAttack+','Actions.Motion+'),1)if kind in b['leaf']),None)
        if typ:
            must(state['locations'].get((b['tick'],b['inner']))==typ,'associated observation')
            affected+=1
    return dict(**q,errors=errors,associated=affected,payload={v.name:sha(v)for v in (h,log,labels)}),state
def report(tag):
    e,f,s,app=verify_study(tag);book=e/'work'/(tag+'-receipts')
    must(read(book/'protocol.json')['protocol']==sha(f),'starts')
    rows=[];data=defaultdict(list);pairs=[]
    for job in s['jobs']:
        k=job[0];case=job[job.index('--case')+1];p=e/'实验'/k;ticket=book/(k+'.json');r=read(ticket)
        n=int(job[job.index('--frames')+1]);tape=e/'实验/prefix_source27_inputs'/(case+'.bin')
        meta=read(p/'manifest.json')
        must(r['exit']==0 and len(r['hashes'])==4 and all(sha(p/h)==v for h,v in r['hashes'].items())and
             meta['case']==read(e/'基准/design02.json')['cases'][case]and meta['options']['tape']['sha']==sha(tape)and
             meta['options']['extra']==json.loads(job[job.index('--extra')+1]),'condition')
        stats,views=inspect_one(p,tape,s['versions'][app],1,n);v,=views
        must(not stats['alarms']and not stats['page_growth']and stats['finished']and stats['callbacks']==n==v.num,'process')
        frame,signal=clock(v.slot,v);window,_=parse(v.slot,signal,n)
        owner,calls=decode(v.slot,n,window)
        ok=bool(not frame['gaps']and window['counts']['valid']and not owner['errors']and
             owner['before']>0 and owner['owners'] and owner['associated']and not stats['lanes'][0]['exceptions'])
        data[case].append((k,signal,calls))
        rows.append(dict(label=k,case=case,checked=ok,metrics=stats,authority=sha(ticket),phase=frame,stage=window['counts'],
             owner=owner,original=draws(v.slot,'original')))
        print('SAMPLE',k,ok,owner['before'],owner.get('missing',0),owner['owners'],owner['errors'],owner['associated'])
    for case,group in data.items():
        for (i,x,a),(j,y,b)in combinations(group,2):
            cut=mismatch(x,y);anchor=cut['first_recorded_change']
            limit=cut['common']if anchor is None else min(cut['common'],anchor+1)
            counts=compare(a,b,limit)
            pairs.append(dict(case=case,left=i,right=j,edge=cut,actors=counts,projection=projection(x['trace'],y['trace'])))
            print('STAGE',case,anchor,counts['first'],counts['matched_rows'],counts['missing_rows'])
    ok=all(v['checked']for v in rows)
    record=dict(checked=ok,authorized=bool(ok and not s['previous']and all(b['actors']['matched_rows']>0
        and not b['projection']['command_changes']for b in pairs)),program=s['versions'][app],condition=s['condition'],
        reference=s['previous'],assignment=sha(f),runs=rows,pairs=pairs,scope='Per-type ordinal is not guaranteed to be the same semantic unit. Only previously specified task classes are covered. Consecutive appearances are not a complete movement or causal trace.')
    dst=e/'核验'/(tag+'_owner.json')
    if dst.exists():must(read(dst)==json.loads(json.dumps(record)),'repeat')
    else:save(dst,record)
    print('CHECKED',ok,'next',record['authorized'])
if __name__=='__main__':
    if sys.argv[1]=='build':create(sys.argv[2])
    elif sys.argv[1]=='plan':plan(*sys.argv[2:4],float(sys.argv[4]),*sys.argv[5:])
    else:report(sys.argv[1])
