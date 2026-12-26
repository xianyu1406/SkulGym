"""Repeated native replay of interval warnings. A pre-assigned suffix cannot make online decisions."""
from dash_factorial import (compare_prefix,endpoint,response,version,confirm,read,sha,slug,save,stamp,must,envroot,
    knobs,FIELDS,inspect_one,projection,decode,load_actor,LEVELS,contrasts,modify,here)
from window_check import account as windows
from dash_question import valid
import time,json,numpy as np,sys
APP='canact27b'
def check_design(buttons,forecasts):
    must(all(valid(k)for k in buttons),'recorded input')
    eligible=[]
    for y in forecasts:
        if not(y['next'] is not None and abs(y['next']-y['aim'])<=2 and y['debit']>0):continue
        event=y['aim'];late=event-7
        must(y['sample'] and all(not q['unlocked']and q['cooldown']>0 for q in y['sample']),'all known conflicts')
        early=next((j for j in range(event-1,0,-1)if buttons[j]&32),None)
        must(early and early+1<late and event+180<=len(buttons) and
           all(not buttons[j]&32 for j in (early-1,early+1,late-1,late,late+1)),'isolated pulse')
        eligible.append(dict(eligible=True,earlier=early,later=late,event=event))
    must(len(eligible)>0 and len({v['event']for v in eligible})==len(eligible),'unique interventions')
    end=max(v['event']for v in eligible)+180
    return [v|dict(end=end)for v in eligible]
def identity():
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');origin=e/'核验/risk_transfer27_ready.json'
    trial=e/'核验/risk_transfer27_timing.json';v=read(origin);t=read(trial)
    proposal=next((e.parent/'小骨实战/原版加速与自主玩家26').glob('28-*.md'))
    source=e/'work/risk_transfer27.json'
    must(v['observer']==sha(trial)and v['method']==sha(here/'window_check.py')and windows(v)==v['totals']and
         t['accepted'] and sha(source)==t['protocol'],'observation')
    positive=[r for r in v['rows']if windows(dict(rows=[r])).get('positive',0)]
    must(len(positive)==1,'single development trajectory')
    pos,=positive;c=pos['case'];i=next(i for i,w in enumerate(t['samples'])if w['case']==c)
    a=t['samples'][i];key=read(source)['allocation'][i]['label'];h=e/'实验'/key/'slot01'
    proof=e/'work/risk_transfer27-receipts'/(key+'.verified.json')
    must(sha(proof)==a['receipt']and sha(h/'options.bin')==a['id'] and all(sha(h/f)==w for f,w in read(proof)['measurement'].items())
        and read(h.parent/'manifest.json')['case']==read(e/'基准/design02.json')['cases'][c],'origin')
    raw=np.fromfile(h/'actions.bin',dtype='<i4').tolist();rules=check_design(raw,pos['forecasts'])
    m=d/'builds'/APP/'engine-only.json';dll=sha(m.parent/'bin/SkulGym.dll')
    must(read(m)['program']==dll and read(m)['extension']==confirm(),'frozen player-free control')
    return dict(parent=sha(origin),source=key,case=c,rules=rules,dll=dll,spec=sha(m),receipt=sha(proof),tape=sha(h/'actions.bin'),
        declaration=sha(proposal),version=version()|{f:sha(here/f)for f in ('window_check.py','reserve_probe.py')}),raw
def sequence(total,extend):
    base=(0,'original')
    if not extend:return [base,base]
    order=[(j,LEVELS[1+(i+j)%3])for i in range(3)for j in range(total)]
    return [base]+order+order[::-1]+[base]
def freeze(name,until,prior=None):
    e=envroot('SKUL_EVIDENCE');x,raw=identity();end=x['rules'][0]['end'];parent=None
    if prior:
        cert=e/'核验'/(slug(prior)+'_reserve.json');data=read(cert)
        must(data['admissible']and data['baseline']is None and data['identity']==x and
           data['enrollment']==sha(e/'work'/(prior+'.json')),'admission')
        parent=dict(tag=prior,sha=sha(cert))
    must(time.time()<until<time.time()+86400,'validity')
    h=e/'实验'/(slug(name)+'_inputs');h.mkdir();jobs=[];tapes={};roles={}
    p=knobs(APP,{});p['LAB_ACTION_AUDIT']='1'
    for i,(j,arm)in enumerate(sequence(len(x['rules']),prior is not None)):
        key=slug(f'{name}_{i:02d}');k=f'{j}_{arm}.bin';f=h/k
        if k not in tapes:
            a=modify(raw,x['rules'][j],arm)
            with f.open('xb')as stream:stream.write(np.array(a,dtype='<i4').tobytes())
            tapes[k]=sha(f)
        roles[key]=dict(arm=arm,index=j,tape=k)
        jobs.append([key,'--case',x['case'],'--mode','engine','--threads','1','--build',APP,'--frames',str(end),
            '--batch','960','--extra',json.dumps(p,separators=(',',':')),'--tape','@runs/'+h.name+'/'+k])
    save(e/'work'/(name+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),
        capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),design=sha(e/'基准/design02.json'),
        versions={APP:x['dll']},baseline=parent,identity=x,tapes=tapes,allocation=roles,jobs=jobs))
    print('PLANNED',len(jobs),end,x['case'],x['rules'])
def confirm_plan(name):
    e=envroot('SKUL_EVIDENCE');x,raw=identity();f=e/'work'/(slug(name)+'.json');s=read(f)
    must(s['identity']==x and s['versions']=={APP:x['dll']}and s['design']==sha(e/'基准/design02.json'),'binding')
    seq=sequence(len(x['rules']),s['baseline']is not None);flags=knobs(APP,{});flags['LAB_ACTION_AUDIT']='1'
    if s['baseline']:
        b=s['baseline'];path=e/'核验'/(slug(b['tag'])+'_reserve.json')
        must(sha(path)==b['sha']and read(path)['admissible']and read(path)['identity']==x,'gate')
    for i,((number,arm),row)in enumerate(zip(seq,s['jobs'],strict=True)):
        k=row[0];role=s['allocation'][k];rule=x['rules'][number]
        target=e/'实验'/(name+'_inputs')/role['tape']
        must(k==f'{name}_{i:02d}' and role==dict(arm=arm,index=number,tape=f'{number}_{arm}.bin')and
           sha(target)==s['tapes'][target.name]and np.fromfile(target,dtype='<i4').tolist()==modify(raw,rule,arm)
           and row==[k,'--case',x['case'],'--mode','engine','--threads','1','--build',APP,'--frames',str(rule['end']),
           '--batch','960','--extra',json.dumps(flags,separators=(',',':')),'--tape','@runs/'+target.parent.name+'/'+target.name],'job')
    return e,f,s
def compare_actual(view,tel,folder):
    n=view.num;meter=load_actor(folder)[0]
    opts=np.fromfile(folder/'options.bin',dtype='<i4').reshape(-1,16)
    checks={}
    def compare(k,a,b):
        where=np.flatnonzero(a!=b)
        if where.size:checks[k]=dict(differences=len(where),first=int(where[0]))
    for k,m in [('fixedDt','fixedDt'),('step_dt','delta'),('scale','speed'),('globalDt','globalDt'),('requested','mask'),
             ('held','held'),('pressed','pressed'),('released','released')]:compare(k,meter[k][:n],view(m))
    for k,m in [('maxHp','hpmax'),('kills','kills'),('gold','gold'),('bones','bone'),('room','roomNext'),
             ('hp','hp'),('x','px'),('y','py'),('taken','taken'),('damage','damage')]:compare(k,meter[k][1:n+1],view(m))
    compare('physics',meter['fixedAfter'][:n]-meter['fixed'][:n],view('fixedNext')-view('fixed'))
    for mask,k in ((1,'usable'),(2,'actions'),(4,'invulnerable'),(8,'evading')):
        compare(k,(opts[:n,3]&mask)!=0,tel[k]>0)
    active=tel['actions']>0;compare('cooldown',np.where(active,tel['remain'],0),np.where(active,meter['dashCd'][:n],0))
    return checks
def report(name):
    e,f,s=confirm_plan(name);x=s['identity'];book=f.parent/(name+'-receipts')
    must(read(book/'protocol.json')['protocol']==sha(f),'dispatch')
    observations={};decisions=[];groups={};anchor=None;allowed=True
    for row in s['jobs']:
        k=row[0];v=s['allocation'][k];arm=v['arm'];index=v['index'];rule=x['rules'][index]
        a,b,event,end=[rule[j]for j in ('earlier','later','event','end')]
        p=e/'实验'/k;receipt=book/(k+'.json');r=read(receipt);m=read(p/'manifest.json')
        tape=e/'实验'/(name+'_inputs')/v['tape']
        must(r['exit']==0 and len(r['hashes'])==4 and all(sha(p/j)==g for j,g in r['hashes'].items())and
             m['case']==read(e/'基准/design02.json')['cases'][x['case']]and
             m['options']['extra']==json.loads(row[row.index('--extra')+1])and m['options']['tape']['sha']==sha(tape),'actual')
        metric,views=inspect_one(p,tape,x['dll'],1,end);view,=views;actual=decode(view)
        must(not metric['alarms']and not metric['page_growth']and view.num==metric['callbacks'],'resources')
        if anchor is None:anchor=(view,actual)
        ref,witness=anchor
        start={'original':end,'extra':b,'release':a,'move':a}[arm];n=min(start,view.num,ref.num)
        match=compare_prefix(view,actual,ref,witness,n)
        origin=compare_actual(view,actual,e/'实验'/x['source']/'slot01')if arm=='original'else {}
        eligible=bool(match['ok']and not origin and n==start and metric['finished']and view.num==end and
            (arm=='original'or all(actual[j][start]==witness[j][start]for j in FIELDS if j!='unity')))
        allowed&=eligible
        key=v['tape'];groups.setdefault(key,[]).append((view,actual))
        decisions.append(dict(label=k,arm=arm,index=index,role=key,receipt=sha(receipt),metrics=metric,prefix=match,
           reference=origin,eligible=eligible,probe=sha(view.slot/'dash-window.bin'),terminal=view.end['terminal']))
    for k,rows in groups.items():
        (u,g),(v,y)=rows;rep=projection(u,v)
        same=all(np.array_equal(g[j],y[j])for j in FIELDS if j!='unity')
        observations[k]=dict(projection=rep,action=same)
        allowed&=bool(rep['equivalent']and same)
    effects=[]
    if allowed and s['baseline']:
        for j,r in enumerate(x['rules']):
            a,b,t=r['earlier'],r['later'],r['event'];cells={}
            for arm in LEVELS:
                v,y=groups['0_original.bin'if arm=='original'else f'{j}_{arm}.bin'][0]
                cells[arm]=dict(earlier=response(v,y,a),later=response(v,y,b),at=endpoint(v,t-1,t),
                        windows={str(h):endpoint(v,a,t+h)for h in (60,180)})
            diffs={str(h):{k:contrasts({arm:cells[arm]['windows'][str(h)][k]for arm in LEVELS})
                   for k in ('hp','damage','taken','kills')}for h in (60,180)}
            effects.append(dict(cells=cells,effects=diffs))
    q=dict(admissible=allowed,identity=x,enrollment=sha(f),baseline=s['baseline'],runs=decisions,replication=observations,effects=effects,
        scope='Preselected overlapping windows from one engineering encounter. Exact projected prefixes. No inference of independent wins or online effects.')
    dest=e/'核验'/(slug(name)+'_reserve.json')
    if dest.exists():must(q==read(dest),'reproduction')
    else:save(dest,q)
    print('VERIFIED',allowed,len(decisions),len(effects),decisions[0]['reference'])
if __name__=='__main__':
    if sys.argv[1]=='plan':freeze(sys.argv[2],float(sys.argv[3]),*sys.argv[4:])
    else:report(sys.argv[1])
