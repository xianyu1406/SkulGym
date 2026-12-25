"""Finite causal probe: a recorded unscaled delta or a fixed step on the same held tape.
This is a diagnostic of time sensitivity. The reference cadence cannot be known in live play.
"""
from engine_run import *
from collections import Counter,defaultdict
from time_review import Trace,table,paired,tapetest
from service_review import service
from async_wait_plan import arm
from async_wait_review import describe
from block_review import seed_bootstrap,interval
import statistics,numpy as np

def timeline(t):
    values=t('unscaled')
    y=values.astype('<f4')
    must(1200<=len(y)<=7200 and np.isfinite(y).all() and np.all((y>0)&(y<1)) and np.array_equal(y,values),'inexact or unsupported recorded interval')
    return y
def materialize(file,raw):
    must(not file.exists()and file.resolve()==file,'record layout')
    with file.open('xb')as f:f.write(raw)
    must(sha(file)==hashlib.sha256(raw).hexdigest(),'written journal')
def pick(e):
    rows=[]
    for study in ('poll_diagnostic25','poll_recheck25'):
        prior=read(e/'核验'/study/'polls.json')
        for name,r in prior['cases'].items():
            if r['settings']=='reference':
                rows.append((name,r['case'],r['states'],r['reserve_warnings']))
    must(len(rows)==8 and len({r[1]for r in rows})==4,'fixed set of paired references')
    return sorted(rows)
def design(label,build,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');slug(label);slug(build)
    root=e/'核验'/(label+'_clocks')
    must(not root.exists()and not (e/'work'/(label+'.json')).exists()and time.time()<until<=time.time()+86400,'finite new test')
    p=e/'基准/cadencepool.panel.json';pool=read(p)
    made=read(d/'builds'/build/'manifest.json')
    must(made['dll']==sha(d/'builds'/build/'bin/SkulGym.dll')and 'DeltaObservation.cs'in made['sources'],'observer')
    jobs=[];pairs=[];digest={};root.mkdir()
    subjects=pick(e)
    for i,(source,case,meter,pressure)in enumerate(subjects):
        h=e/'实验'/source/'slot01';t=Trace(h)
        must(sha(h/'meter-000.f64')==meter and t.spec['case']==pool['cases'][case]and
             t.spec['options']['extra']==arm('reference'),'reference')
        commands=t.recording/'actions.bin';tapetest(t,commands)
        data=timeline(t);a=root/('input%02d.bin'%i)
        materialize(a,commands.read_bytes());materialize(a.with_suffix('.delta'),data.tobytes())
        must(a.stat().st_size==4*t.num,'tape')
        order=['recorded','fixed']if i%2 else['fixed','recorded']
        order+=order[::-1];tags=[]
        for j,mode in enumerate(order):
            name=slug(f'{label}_{i}_{j}');tags.append(name);digest[name]=sha(a)
            cfg=dict(arm('required'),LAB_DELTA_TEST=mode)
            jobs.append([name,'--case',case,'--panel','cadencepool','--mode','full','--build',build,'--frames',str(t.num),
                '--threads','1','--batch','960','--extra',json.dumps(cfg,separators=(',',':')),'--tape',str(a)])
        pairs.append(dict(capture=source,case=case,index=i,n=t.num,order=order,runs=tags,
                 pressure=pressure,meter=meter,control=sha(a),delta=sha(a.with_suffix('.delta'))))
    save(e/'work'/(label+'.json'),dict(issued=stamp(),until=until,jobs=jobs,identity=pairs,input_sha=digest,panel='cadencepool',
         extra_design=sha(p),design=sha(e/'基准/design02.json'),driver=sha(here/'engine_run.py'),
         guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),versions={build:made['dll']},
         audit={f:sha(here/f)for f in ['delta_contrast.py','build_delta_observer.py','support/DeltaObservation.cs.in','async_wait_review.py']},
         purpose='Replay the measured unscaled frame durations from eight already observed paced controls. No time-scale, capture interval, random or gameplay values injected. Compare position prefix, same room transition, physical steps, state and endpoint differences versus each own reference. Each original start has two input references and is the independent unit. Early termination counts as missing. Include pressure and negative results. Not a live policy.'))
    print('FROZEN exogenous-clock sensitivity',len(jobs),sum(q['n']for q in pairs)*4)
def clipped(x,y,keys):
    n=min(x.num,y.num);last=max(x.num,y.num)
    bad=np.logical_or.reduce([x(k)[:n]!=y(k)[:n]for k in keys])
    changed=np.flatnonzero(bad)
    return dict(first=int(changed[0])if len(changed)else n,frac=float((bad.sum()+last-n)/last),missing=last-n)
def validate_interval_log(file,expected,n,kind,total_calls):
    raw=file.read_bytes();length,total,extra=struct.unpack_from('<iii',raw)
    must((length,total)==(n,len(expected)) and len(raw)==12+8*n and extra>=0,'recorded counts')
    lines=np.frombuffer(raw,dtype=[('used','<i4'),('step','<f4')],offset=12)
    ref=expected[:n]if kind=='recorded'else np.full(n,np.float32(1./60.))
    must(np.all(lines['used']>=0)and np.array_equal(lines['step'],ref),'feed mismatch')
    must(int(lines['used'].sum())+extra==total_calls,'counted reads')
    return dict(in_span=int(lines['used'].sum()),outside=extra,ticks=int(np.count_nonzero(lines['used'])),proof=sha(file))
def criteria(x,y):
    cp=paired(x,y);must(cp['commands']['mask']['changed']==0 and cp['commands']['held']['changed']==0,'same inputs')
    delta=clipped(x,y,['px','py','vx','vy','floor']);core=clipped(x,y,'px py vx vy floor roomNext hp hpmax damage taken kills bosses gold bone'.split())
    n=cp['common'];left=x('fixedNext')-x('fixed');right=y('fixedNext')-y('fixed')
    a=first_room(x);b=first_room(y)
    return dict(position_prefix=delta['first'],position_distance=delta['frac'],core_prefix=core['first'],core_distance=core['frac'],
                room3=b,source_room3=a,room_arrival_agreement=int((a is None)==(b is None)),
                clock_diffs=cp['groups']['scaled']['changed'],physics_changed=int(np.sum(left[:n]!=right[:n])),
                common=n,missing=core['missing'],match_endpoint=int(all(cp['endpoint'].values())and cp['terminal_equal']),
                rng_first_equal=cp['groups']['random']['prefix']>0)
def first_room(t):
    j=np.flatnonzero(t('roomNext')>=3)
    return int(j[0])if len(j)else None
def review(key,output):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');path=e/'work'/(slug(key)+'.json');spec=read(path)
    must(all(sha(here/k)==v for k,v in spec['audit'].items()),'script')
    cohort=defaultdict(list);cases={};seen=Counter()
    commands={row[0]:row for row in spec['jobs']}
    for g in spec['identity']:
        q=e/'实验'/g['capture']/'slot01';source=Trace(q);expected=timeline(source)
        must(sha(q/'meter-000.f64')==g['meter']and sha(source.recording/'actions.bin')==g['control'],'history')
        records=[]
        for name,mode in zip(g['runs'],g['order'],strict=True):
            cmd=commands[name];f=e/'实验'/name;h=f/'slot01';s,log=service(f)
            must(s['controlled_inputs']==s['callback_count']and not s['sentinels']['query_faults'],'frame coverage')
            t=Trace(h);opt=t.spec['options']
            must(opt['extra']==dict(arm('required'),LAB_DELTA_TEST=mode)and t.num<=g['n'],'exposure')
            tape=Path(cmd[cmd.index('--tape')+1])
            must(sha(tape)==g['control']and sha(tape.with_suffix('.delta'))==g['delta'],'supplied timeline')
            tapetest(t,tape)
            obs=describe(t,mode,read(d/'builds'/opt['build']/'calls.json')['sequence'])
            count=validate_interval_log(h/'delta-test.bin',expected,t.num,mode,table(h/'domain-000.tsv')['dtCalls'])
            v=criteria(source,t)
            v.update(name=name,mode=mode,frame_count=t.num,terminal=t.end['terminal'],income=s['effective_active_hz'],exposure=count,
                   unverified=bool(obs['unconfirmed']or s['resources']['pressure']or g['pressure']),acknowledgement=obs['unconfirmed'])
            records.append(v);seen[name]+=1
        cohort[g['case']].extend(records)
        cases[g['capture']]=records
        print(g['capture'],[(v['mode'],v['position_prefix'],v['room3'],v['exposure']['outside'])for v in records])
    must(len(seen)==len(commands)and all(x==1 for x in seen.values()),'assignments')
    summary={}
    for name in ['position_prefix','position_distance','core_prefix','core_distance','room_arrival_agreement','match_endpoint']:
        delta={}
        for k,rows in cohort.items():
            fixed=[y[name]for y in rows if y['mode']=='fixed'];custom=[y[name]for y in rows if y['mode']=='recorded']
            must(len(fixed)==len(custom)==4,'paired reference')
            delta[k]=statistics.mean(custom)-statistics.mean(fixed)
        summary[name]=dict(average=statistics.mean(delta.values()),starts=delta)
    save(e/'核验'/(slug(output)+'.json'),dict(assignment=sha(path),measurements=cases,script=sha(Path(__file__)),effects=summary,
        limit='Changing a previously observed time sequence is an off-policy diagnosis. No value can be used as an input from the future during live play. Matched wall intervals do not imply identical game states.'))
    print('PASS timing observations',len(seen))
if __name__=='__main__':
    if sys.argv[1]=='plan':design(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:review(*sys.argv[1:3])
