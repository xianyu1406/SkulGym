"""Same two candidate stress starts on the frozen binary and on the instrumented reference.
This extra comparison was specified after observing the selected candidate. No rerolls.
"""
from engine_run import *
from mirror_check import N,classify
from decision_pass import prepare,strict_int,lag,expose
from journal_review import check
from journal_trial import options
from session_health import lane
from evidence import result
from collections import defaultdict,Counter
import numpy as np,gzip

def make(label,case,panel,role):
    row=[slug(label),'--case',slug(case),'--panel',slug(panel),'--mode','auto','--batch','960','--frames',str(N)]
    if role=='stock':return row+['--build','stock','--threads','0']
    must(role=='reference','arm')
    return row+['--build','journal25','--threads','1','--extra',json.dumps(options('original'),separators=(',',':'))]
def plan(label,source,prior,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(source)+'.json');q=e/'核验'/(slug(prior)+'.json')
    v=read(p);initial=read(q)
    must(time.time()<until<=time.time()+86400 and initial['registration']==sha(p)and len(initial['observations'])==4,'finished candidate series')
    new=[];roles={};traits={}
    for j,c in enumerate(v['jobs']):
        old=c[0];case=c[c.index('--case')+1]
        order=['stock','reference']if j in (0,1)else['reference','stock']
        for i,role in enumerate(order):
            tag=slug(f'{label}_{j}_{i}');roles[tag]=role;traits[tag]=v['roles'][old]
            new.append(make(tag,case,v['panel'],role))
    old=read(e/'基准/controller.json')['files']['bin/SkulGym.dll']
    must(sha(d/'stage9b/bin/SkulGym.dll')==old,'old binary')
    data=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
         binaries=dict(stock=old,journal25=v['versions']['journal25']),design=v['design'],panel=v['panel'],extra_design=v['extra_design'],
         earlier=source,original=sha(p),record=prior,earlier_result=sha(q),jobs=new,roles=roles,traits=traits,
         audit={k:sha(here/k)for k in ('mirror_check.py','mirror_contrast.py','journal_review.py','decision_pass.py','session_health.py')},
         purpose='Follow up all four independently observed early failures. Equal starting conditions, old default controller vs same clock and pre-intervention transaction path, two starts per origin per condition, 288k maximum. Keep same endpoint definitions. Inspect first 1000 and 3000 combat opportunities, gross progress delta, taken, defensive edges, first skull and timing. No score or attribution to a specific decision.')
    save(e/'work'/(slug(label)+'.json'),data)
    print('ADDITIONAL CONTROL',len(new),list(traits.values()))
def moments(table,end,targets=(1000,3000)):
    live=expose(strict_int(table['live']))['fighting']
    index=np.flatnonzero(live);down=lag(strict_int(table['pressed']),int(end['pressed']))
    sent=strict_int(table['sent']);dodge=((sent&32)!=0)&((down&32)!=0)&(table['defensive']==1)
    def at(n):
        if n>len(index):return None
        first=int(index[0]);last=int(index[n-1]);selected=index[:n]
        def delta(k):return float(table[k][last]-table[k][first])
        return dict(first=first,last=last,opportunities=n,elapsed_inputs=last-first,
           taken=delta('taken'),gross=delta('damage'),hp_delta=delta('hp'),defensive_edges=int(np.sum(dodge[selected])),
           cooldown_ready=int(np.sum((strict_int(table['ready'][selected])&1)!=0)),
           attacks=int(np.sum(table['action'][selected]==2)),skill=int(np.sum(table['action'][selected]==3)),
           predicted=int(np.sum(table['nForecast'][selected]>0)))
    return dict(usable=len(index),observed={str(k):at(k)for k in targets})
def run(e,name,profile,role,bin0):
    h=e/'实验'/slug(name);u=h/'slot01';o=read(h/'manifest.json')
    must(o['case']==profile and read(u/'admission.json')['dll']==bin0 and o['options']['frames']==N,'same start and max')
    first=read(u/'e000/entry.json');last=read(u/'e000/latest.json');r=read(u/'e000/result.json');flags=classify(first,last)
    must(flags['begin']and len(set(first['tech']))==profile['request']['techMask'].bit_count()and first['tech']==last['tech']and
         first['traits']==last['traits']==profile['request']['traits'],'applied settings')
    raw=role=='stock';v=prepare(u,check_meter=not raw);report=result(h)
    hist=u if raw else u/'sample-000';columns=read(hist/'planmeta.json')['columns'].split()
    with gzip.open(hist/'ledger.bin.gz','rb')as f:a=np.frombuffer(f.read(),'<f4').reshape(-1,len(columns))
    frame=moments({k:a[:,i]for i,k in enumerate(columns)},last)
    must(frame['usable']==v['live']['fighting']['n'],'eligibility')
    details=lane(u,1,False);additional=None if raw else check(h,'both'if role=='candidate'else'original',bin0)
    points=[]
    with gzip.open(hist/'states.jsonl.gz','rb')as f:
        for line in f:
            s=json.loads(line)
            if (s.get('skull')or'')not in ('','Skul')or s.get('nextSkull'):
                points.append(dict(t=s['frame'],room=s['room'],skull=s.get('skull'),alternate=s.get('nextSkull')))
                break
    flags0=dict(alignment=sum((v['alignment']or{}).values()),control=sum(v['issues'].values()),last=int(not v['terminal_connected']),
        pressure=report['resource']['pressure'],stalled=details['metrics']['stalled'],new_checks=0 if raw else sum(additional['issues'].values()))
    return dict(label=name,arm=role,controller=bin0,inputs=v['frames'],elapsed=r['wall'],terminal=v['terminal'],markers=flags,
        end={k:last.get(k)for k in ('hp','maxHp','taken','damage','healing','room','chapter','map','skull','nextSkull','resultSource',
            'clearedLevel','wins','tech','traits','playSeconds','bossKills','kills')},window=frame,gear=points[0]if points else None,issues=flags0,
        events=details['types'],proof=v['ledger'],stream=v['control_path'],snapshot=sha(hist/'states.jsonl.gz'))
def review(label,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(label)+'.json');p=read(f)
    q=e/'work'/(p['earlier']+'.json');diagnosis=read(q);panel=e/'基准'/(p['panel']+'.panel.json')
    must(all(sha(here/k)==v for k,v in p['audit'].items())and sha(q)==p['original']and sha(panel)==p['extra_design']and
        sha(e/'核验'/(p['record']+'.json'))==p['earlier_result'],'plan')
    profiles=read(panel)['cases'];records=defaultdict(lambda:defaultdict(list))
    for schedule in (diagnosis,p):
        for cmd in schedule['jobs']:
            name=cmd[0];original=schedule is diagnosis;key=cmd[cmd.index('--case')+1]
            role='candidate'if original else schedule['roles'][name]
            if not original:must(cmd==make(name,key,p['panel'],role),'assigned command')
            digest=(diagnosis['versions']if original else p['binaries'])[cmd[cmd.index('--build')+1]]
            trait=diagnosis['roles'][name]if original else p['traits'][name]
            v=run(e,name,profiles[key],role,digest);records[trait][role].append(v)
            print(name,trait,role,v['inputs'],v['terminal'],v['end']['room'],v['issues'],flush=True)
    must(set(records)=={'none','full'}and all(len(v)==3 and all(len(x)==2 for x in v.values())for v in records.values()),'all conditions')
    save(e/'核验'/(slug(out)+'.json'),dict(registration=sha(f),program=sha(Path(__file__)),rows=records,
        scope='Fixed profile, different action histories. Observational states use pre-action values at the first and last of N ready combat observations. Damage progress is gross. An input edge does not imply movement, invulnerability or causal success. No retries or estimation of a population win probability.'))
    print('PRESERVED',len(diagnosis['jobs'])+len(p['jobs']))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],sys.argv[4],float(sys.argv[5]))
    else:review(*sys.argv[1:3])
