"""Measure opportunity to see the same native component, not rates on unequal play histories.
No forced drops, actor changes, input tapes or teleportation.
"""
from engine_run import *
from decision_pass import prepare
from session_health import scan
from exception_context import classify
from collections import Counter
import csv,gzip
SOURCE='enginefin_0'
def schedule(key,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');q=e/'work/confirmation25.json';p=read(q)
    h=e/'基准'/(p['panel']+'.panel.json');case=read(h)['cases'][SOURCE]
    must(sha(h)==p['extra_design']and case['request']['difficulty']==-1 and not any(case['request']['traits']),'natural profile')
    must(time.time()<until<=time.time()+86400 and sha(d/'stage9b/bin/SkulGym.dll')==p['binaries']['stock'],'conditions')
    series=[]
    for i,n in enumerate((0,1,1,0)):
        z=slug(f'{key}_{i}')
        series.append([z,'--build','stock','--threads',str(n),'--panel',p['panel'],'--case',SOURCE,'--mode','auto','--batch','960','--frames','115200'])
    path=e/'work'/(slug(key)+'.json')
    save(path,dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
          binary=p['binaries']['stock'],design=p['design'],prior=sha(q),panel=p['panel'],extra_design=sha(h),jobs=series,
          audit={k:sha(here/k)for k in ('lifecycle_exposure.py','session_health.py','exception_context.py','decision_pass.py')},
          purpose='After the independent panel: four frozen unmodified runs on the normal zero-trait profile where weapon cleanup exceptions occurred. Triple the budget only, default and one job worker in reverse pairs. Compare observed skull and skill occurrence, stage, terminal and component error in every run. Keep non-exposure and early ends. No rate or win estimates.'))
    print('REGISTERED',len(series),path.name)
def sightings(path):
    hits=[];skills=Counter();n=0;last=-1
    if not path.exists():return None
    with gzip.open(path,'rb')as f:
        for z in f:
            if not z.strip():continue
            n+=1
            if b'Ghoul'not in z:continue
            q=json.loads(z);in_front=q['skull'].split('_')[0]=='Ghoul';in_back=q['nextSkull'].split('_')[0]=='Ghoul'
            if not in_front and not in_back:continue
            must(q['frame']>=last,'witness chronology')
            last=q['frame']
            if in_front:skills[(q.get('skill1')or'')+' | '+(q.get('skill2')or'')]+=1
            hits.append({k:q.get(k)for k in ('frame','room','chapter','map','skull','nextSkull')})
    return dict(history=sha(path),observations=n,observed=len(hits),first=hits[0]if hits else None,last=hits[-1]if hits else None,skills=skills)
def one(name):
    e=envroot('SKUL_EVIDENCE');p=e/'实验'/slug(name);h=p/'slot01';log=h/'player.log'
    spec=read(p/'manifest.json');o=spec['options'];q=read(p/'safety.json')
    must(o['mode']=='auto'and o['slots']==o['repeats']==1 and not q['faults']and q['no_clients']and q['original_binaries_unchanged']and q['save_unchanged'],'closed')
    book=h/'sample-000'if(h/'sample-000').exists()else h;proof=sightings(book/'states.jsonl.gz')
    raw=log.read_text(encoding='utf-8-sig',errors='replace').splitlines();marks,events=scan(raw)
    extra=classify(raw,events)
    points=[x for x in extra if '.GhoulHook.'in x['observed_owner']]
    end=read(h/'e000/latest.json')
    details=prepare(h,check_meter=(h/'meter-000.f64').is_file())
    pressure=sum(int(bool(json.loads(v)['pressure']))for v in (p/'resources.jsonl').read_bytes().splitlines()if v.strip())
    return dict(name=name,original=o['build']=='stock',threads=o['threads'],controller=read(h/'admission.json')['dll'],log=sha(log),
       maximum=o['frames'],size=details['frames'],terminal=details['terminal'],pressure=pressure,input=details['issues'],
       chamber=end['room'],chapter=end['chapter'],equipment=[end['skull'],end['nextSkull']],exposure=proof,hooks=points,
       all_events=Counter(e['observed_owner']for e in extra),stage_loads=marks,case=o['case'])
def historical():
    e=envroot('SKUL_EVIDENCE')
    p=e/'成本/snapshot07/attempts.csv';rows={}
    with p.open(encoding='utf-8-sig')as stream:
        candidates=[z['tag']for z in csv.DictReader(stream)if z['mode']=='auto'and z['build']=='stock']
    for tag in ('liverates25','confirmation25'):
        candidates.extend(c[0]for c in read(e/'work'/(tag+'.json'))['jobs']if c[c.index('--build')+1]=='stock')
    for k in candidates:
        h=e/'实验'/slug(k)/'slot01';f=h/'player.log';s=h/'states.jsonl.gz'
        must(k not in rows,'duplicate')
        proof=sightings(s)
        rows[k]=dict(events=f.read_bytes().count(b'GhoulHook.'),log=sha(f),snapshot=proof['history']if proof else None,
           exposure=proof['observed']if proof else None,case=read(h.parent/'manifest.json')['options']['case'])
    return rows
def audit(key,name):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    must(all(sha(here/k)==v for k,v in s['audit'].items()),'preserve observer')
    q=e/'work/confirmation25.json';z=read(q);h=e/'基准'/(s['panel']+'.panel.json')
    must(sha(q)==s['prior']and sha(h)==s['extra_design']==z['extra_design'],'same start')
    observations={}
    for group,study in [('earlier',z),('extended',s)]:
        members=[]
        for job in study['jobs']:
            if job[job.index('--case')+1]!=SOURCE:continue
            tag=job[0];r=one(tag);r['role']=study['roles'][tag]if group=='earlier'else'stock'
            must(read(e/'实验'/tag/'manifest.json')['case']==read(h)['cases'][SOURCE],'loaded start')
            if group=='extended':must(r['controller']==s['binary']and r['original']and r['threads']==int(job[job.index('--threads')+1]),'control')
            members.append(r)
            print(group,tag,r['size'],r['terminal'],r['chamber'],r['exposure']['observed']if r['exposure']else None,len(r['hooks']),r['pressure'])
        observations[group]=members
    must(len(observations['earlier'])==6 and len(observations['extended'])==4,'all cases')
    lookup=historical()
    summary=dict(logs=len(lookup),incidents=sum(x['events']for x in lookup.values()),available=sum(x['snapshot']is not None for x in lookup.values()),
         present=sum(bool(x['exposure'])for x in lookup.values()))
    save(e/'核验'/(slug(name)+'.json'),dict(protocol=sha(p),code=sha(Path(__file__)),historical=lookup,screen=summary,cohorts=observations,
       scope='Historic records overlap the earlier panel. Telemetry samples are sparse. No positive sample is not proof of no exposure. Four longer cases cannot identify incidence, technology benefit, impact on game or causation.'))
    print('SCREEN',summary)
if __name__=='__main__':
    if sys.argv[1]=='plan':schedule(sys.argv[2],float(sys.argv[3]))
    else:audit(*sys.argv[1:3])
