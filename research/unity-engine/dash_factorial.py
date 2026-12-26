"""Prospective local counterfactual test. Only a single legal press bit changes at either intervention."""
from action_availability import *
from dash_question import assignment,modify,contrasts,LEVELS
import struct

PROJECTION=('mask held sampled pressed released room roomNext px py vx vy hp hpmax floor damage taken kills bosses '
    'gold bone seed randomA randomB randomC randomD globalDt speed delta fixedDt').split()

def version():
    return dict(**code(),**{k:sha(here/k)for k in ('dash_factorial.py','dash_question.py','test_dash_question.py')})
def select():
    e=envroot('SKUL_EVIDENCE');proposal={}
    for case in SOURCES:
        origin=bind(case);d=e/'实验'/origin['name']/'slot01'
        actions=np.fromfile(d/'actions.bin',dtype='<i4').tolist()
        t=load_actor(d)[0]
        rule=assignment(actions,t['taken'].tolist())
        proposal[case]=dict(origin=origin,rule=rule)
    return proposal

def freeze(key,prerequisite):
    e=envroot('SKUL_EVIDENCE');before=e/'work'/(slug(prerequisite)+'.json')
    must(before.is_file()and not(before.parent/(prerequisite+'-receipts')).exists(),'pre-availability design')
    save(e/'核验'/(slug(key)+'.json'),dict(time=stamp(),code=version(),before=sha(before),choice=select(),
         primary='Each preselected first positive counter event. Compare observed incoming damage after the last pre-hit press up to 60 controls after the observed hit in the independent original trajectory. Count all costs from the earlier press, not just the hit.',
         secondary='The same prefix through another 180 controls after the event. Outgoing damage, health, readiness, entered dash and actual evasion are separate measurements. Keep earlier death and unmatched branches as unresolved. Report all four cells and both replicates.',
         limitations='One probe for each of two deterministic engineering fixtures. This hindsight intervention is not an executable rule. No advance selection on dash readiness. Real inputs only. The rest of the recorded tape is held fixed despite state changes, so separate conditional effects from closed-loop task value.'))
    print('FROZEN',{k:v['rule']for k,v in select().items()})

def plan(name,basis,eligibility,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    pre=e/'核验'/(slug(basis)+'.json');v=read(pre);elig=e/'核验'/(slug(eligibility)+'.json');a=read(elig)
    must(v['code']==version()and v['choice']==select()and a['source']==v['before']and a['all_matched']and
         time.time()<until<=time.time()+86400,'preparation')
    tag='canact27b';h=d/'builds'/tag;program=sha(h/'bin/SkulGym.dll')
    must(read(h/'engine-only.json')['extension']==confirm()and all(
       item['run']['lanes'][0]['zero_ai']for row in a['evidence'].values()for item in row['native']),'fixed workload')
    path=e/'实验'/(slug(name)+'_inputs');path.mkdir()
    files={};jobs=[];roles={}
    for j,case in enumerate(SOURCES):
        ref=v['choice'][case];mask=ref['rule'];must(mask['eligible'],'event criterion')
        src=e/'实验'/ref['origin']['name']/'slot01/actions.bin';seq=np.fromfile(src,dtype='<i4').tolist()
        order=list(LEVELS)
        if j:order=order[2:]+order[:2]
        for arm in order:
            f=path/(case+'-'+arm+'.bin')
            data=modify(seq,mask,arm)
            with f.open('xb')as writer:writer.write(struct.pack('<%di'%len(data),*data))
            files[f.name]=sha(f)
        flags=knobs(tag,{});flags['LAB_ACTION_AUDIT']='1'
        for i,arm in enumerate(order+order[::-1]):
            k=slug(f'{name}_{case}_{i}');roles[k]=dict(case=case,arm=arm)
            jobs.append([k,'--case',case,'--mode','engine','--threads','1','--build',tag,
                 '--frames',str(mask['end']),'--batch','960','--extra',json.dumps(flags,separators=(',',':')),
                 '--tape','@runs/'+path.name+'/'+case+'-'+arm+'.bin'])
    save(e/'work'/(name+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
         capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={tag:program},code=version(),jobs=jobs,
         eligibility=sha(elig),basis=sha(pre),proposal=v['choice'],allocation=roles,tapes=files,
         scope='Each arm two independent cold boots. Only recorded masks and one 2x2 intervention. Every accepted prefix must match the original including action availability, core state, random and physics. Screen order reversed.'))
    print('REGISTERED',len(jobs),sum(int(t[t.index('--frames')+1])for t in jobs))

def compare_prefix(view,observed,baseline,availability,n):
    must(n>0 and n<=min(view.num,baseline.num),'eligible prefix bounds')
    changed={k:int(np.count_nonzero(view(k)[:n]!=baseline(k)[:n]))for k in PROJECTION}
    changed.update(fixed=int(np.count_nonzero((view('fixedNext')-view('fixed'))[:n]!=(baseline('fixedNext')-baseline('fixed'))[:n])))
    for col in FIELDS:
        if col!='unity':changed['action_'+col]=int(np.count_nonzero(observed[col][:n]!=availability[col][:n]))
    return dict(n=n,ok=not any(changed.values()),mismatches={k:v for k,v in changed.items()if v},
                repeat_differences=int(np.count_nonzero(view('inputRepeat')[:n]!=baseline('inputRepeat')[:n])),
                double_differences=int(np.count_nonzero(view('inputDouble')[:n]!=baseline('inputDouble')[:n])))

def endpoint(t,start,stop):
    if t.num<stop:return None
    return {k:float(t(k)[stop-1]-t(k)[start-1])for k in ('taken','damage','hp','kills')}
def response(t,record,j):
    if j>=t.num:return None
    tail=record[j+1:min(t.num,j+5)]
    return dict(at=j,action=int(t('mask')[j]),edge=bool(int(t('pressed')[j])&32),
        can=int(record['usable'][j]),running=int(record['running'][j]),evading=int(record['evading'][j]),
        remaining=float(record['remain'][j]),protected=int(record['invulnerable'][j]),
        active_later=bool(np.any(tail['running']>0)),evasive_later=bool(np.any(tail['evading']>0)))
def verify(name,base_tag,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');s=read(f);book=f.parent/(name+'-receipts')
    base=read(e/'work'/(slug(base_tag)+'.json'))
    must(sha(f)==read(book/'protocol.json')['protocol']and s['code']==version()and s['proposal']==select()and
        s['versions']==base['versions'],'study identity')
    body={}
    for case in SOURCES:
        p=s['proposal'][case];r=p['rule'];a=r['earlier'];b=r['later'];event=r['event']
        refname=next(k[0]for k in base['jobs']if k[k.index('--case')+1]==case)
        ref=Trace(e/'实验'/refname/'slot01');reads=decode(ref)
        src=e/'实验'/p['origin']['name']/'slot01/actions.bin';buttons=np.fromfile(src,dtype='<i4').tolist()
        trials={k:[]for k in LEVELS};views={k:[] for k in LEVELS}
        for cmd in s['jobs']:
            key=cmd[0];spec=s['allocation'][key]
            if spec['case']!=case:continue
            arm=spec['arm'];h=e/'实验'/key;receipt=book/(key+'.json');q=read(receipt);tape=e/'实验'/(name+'_inputs')/(case+'-'+arm+'.bin')
            must(sha(tape)==s['tapes'][tape.name]and np.fromfile(tape,dtype='<i4').tolist()==modify(buttons,r,arm),'actual bit difference')
            config=read(h/'manifest.json')
            must(q['exit']==0 and len(q['hashes'])==4 and all(sha(h/k)==v for k,v in q['hashes'].items()) and
                 config['case']==ref.spec['case']and config['options']['extra']==json.loads(cmd[cmd.index('--extra')+1])
                 and config['options']['tape']['sha']==sha(tape),'realized actions')
            m,series=inspect_one(h,tape,next(iter(s['versions'].values())),1,r['end']);t=series[0];actual=decode(t)
            must(not m['alarms']and not m['page_growth']and t.num==m['callbacks'],'monitor')
            expected_start={'original':r['end'],'release':a,'extra':b,'move':a}[arm]
            match=compare_prefix(t,actual,ref,reads,min(t.num,expected_start))
            match['eligible']=match['ok'] and t.num>=expected_start
            check_initial=bool(t.num>expected_start and expected_start<ref.num and all(
              actual[c][expected_start]==reads[c][expected_start]for c in FIELDS if c!='unity'))if arm!='original'else t.num==r['end']
            match['eligible']=match['eligible']and check_initial
            rows={str(k):endpoint(t,a,event+k)for k in (60,180)}
            trials[arm].append(dict(label=key,receipt=sha(receipt),reader=sha(t.slot/'dash-window.bin'),metrics=m,
                prefix=match,first=response(t,actual,a),later=response(t,actual,b),windows=rows,
                at_contact=endpoint(t,event-1,event),terminal=t.end['terminal']))
            views[arm].append((t,actual))
        usable=True;replication={}
        for k,items in views.items():
            must(len(items)==2,'both attempts')
            (ta,da),(tb,db)=items
            compare=projection(ta,tb)
            actions=all(np.array_equal(da[x],db[x])for x in FIELDS if x!='unity')
            ok=compare['equivalent']and actions and all(r0['prefix']['eligible']and r0['metrics']['finished']for r0 in trials[k])
            replication[k]=dict(ok=ok,compare=compare,actions_equal=actions);usable=usable and ok
        effects={}
        if usable:
            for length in ('60','180'):
                effects[length]={metric:contrasts({k:trials[k][0]['windows'][length][metric]for k in LEVELS})for metric in ('taken','hp','damage','kills')}
        body[case]=dict(usable=usable,design=r,trials=trials,replication=replication,effects=effects)
        print(case,'accepted',usable,[(k,replication[k]['ok'],trials[k][0]['windows']['60'],trials[k][0]['later'])for k in LEVELS],flush=True)
    save(e/'核验'/(slug(out)+'.json'),dict(study=sha(f),base=sha(e/'work'/(base_tag+'.json')),code=version(),analysis=body,
       scope='Frozen suffix intervention, not interactive play. Conditioning on the first counter event in a known trajectory does not establish a general online rule. Unmeasured internal state is outside the projection.'))
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze(*sys.argv[2:4])
    elif sys.argv[1]=='plan':plan(*sys.argv[2:5],float(sys.argv[5]))
    else:verify(*sys.argv[1:4])
