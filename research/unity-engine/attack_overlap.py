"""A follow-up for an observed attack interrupting the end of an actual dash.
No runtime policy receives an event index. Counterfactual replay only.
"""
from dash_factorial import *
from dash_question import valid
CONTROL=('unchanged','no_attack','shifted','shifted_no_attack')
def qualify(q,action,pre,post):
    return bool(q['usable'] and action&64 and pre['running']>0 and pre['evading']>0 and
           post['running']==post['evading']==0)
def omit(tape,at):
    out=list(tape)
    must(0<at<len(out)-1 and out[at]&64 and not out[at-1]&64 and not out[at+1]&64,'isolated press')
    out[at]&=~64
    must(all(valid(x)for x in out) and sum(x!=y for x,y in zip(tape,out))==1,'one attack only')
    return out

def derive():
    e=envroot('SKUL_EVIDENCE');f=e/'核验/dash_first27_result.json';q=read(f)
    must(q['code']==version()and len(q['analysis'])==2,'prior experiment')
    eligibility=[];items={}
    for case,v in q['analysis'].items():
        at=v['design']['event']-1
        case_rows={}
        for mode in ('original','move'):
            sample=v['trials'][mode][0];x=Trace(e/'实验'/sample['label']/'slot01');actions=decode(x)
            must(sha(x.slot/'dash-window.bin')==sample['reader']and sha(x.slot/'meter-000.f64')==sample['metrics']['lanes'][0]['meter'],'sealed input')
            taken=float(x('taken')[at]-x('taken')[at-1])
            decision=qualify(v,int(x('mask')[at]),actions[at],actions[at+1])
            case_rows[mode]=dict(source=sample['label'],meter=sha(x.slot/'meter-000.f64'),actor=sha(x.slot/'dash-window.bin'),
                now=int(x('mask')[at]),observed=decision,taken=taken,at=at)
        ready=case_rows['move']['observed'] and case_rows['move']['taken']>0 and case_rows['move']['now']==case_rows['original']['now']
        eligibility.append(dict(case=case,present=ready,record=case_rows))
        if ready:items[case]=case_rows
    return dict(check=sha(Path(__file__)),prior=sha(f),assignments=eligibility,selected=items,software=version())

def setup(tag,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');data=derive()
    must(time.time()<until<=time.time()+86400 and data['selected'],'new finite allocation')
    frozen=read(e/'work/dash_first27.json');build=next(iter(frozen['versions']))
    folder=e/'实验'/(slug(tag)+'_inputs');folder.mkdir()
    jobs=[];roles={};files={}
    for case,prior in data['selected'].items():
        order=('unchanged','shifted_no_attack','shifted','no_attack')
        for mode in order:
            start='move'if mode.startswith('shifted')else'original'
            src=e/'实验/dash_first27_inputs'/(case+'-'+start+'.bin')
            must(sha(src)==frozen['tapes'][src.name],'prior tape')
            a=np.fromfile(src,dtype='<i4').tolist()
            if mode.endswith('no_attack'):a=omit(a,prior[start]['at'])
            file=folder/(case+'-'+mode+'.bin')
            with file.open('xb')as f:f.write(struct.pack('<%di'%len(a),*a))
            files[file.name]=sha(file)
        for i,variant in enumerate(order+order[::-1]):
            path=folder/(case+'-'+variant+'.bin')
            spec=next(o.copy()for o in frozen['jobs']if o[o.index('--case')+1]==case)
            label=slug(f'{tag}_{case}_{i}');spec[0]=label
            spec[spec.index('--tape')+1]='@runs/'+folder.name+'/'+path.name
            jobs.append(spec);roles[label]=dict(case=case,variant=variant)
    save(e/'work'/(tag+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
       capacity=sha(here/'capacity.py'),design=frozen['design'],versions=frozen['versions'],derivation=data,roles=roles,tapes=files,jobs=jobs,
       question='At the known hit command, after the shifted dash, does omitting that attack keep native evasion active one update longer and avoid immediate loss? Require prefix agreement and mutually repeated traces. Include the corresponding original-timing pair, exposure after 60 and 180 steps, and changes in outgoing damage. No inference about other attacks.'))
    print('SCHEDULED',len(jobs),list(data['selected']))

def readback(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p);book=p.parent/(tag+'-receipts')
    must(s['derivation']==derive()and read(book/'protocol.json')['protocol']==sha(p),'version')
    report={}
    for case,base in s['derivation']['selected'].items():
        t0=base['move']['at'];rows={};sets={};rep={}
        for mode in CONTROL:
            original='move'if mode.startswith('shifted')else'original'
            t=Trace(e/'实验'/base[original]['source']/'slot01');trace0=decode(t)
            mask=t('mask').astype('i4').tolist()
            if mode.endswith('no_attack'):mask=omit(mask,t0)
            trials=[];views=[]
            for job in s['jobs']:
                name=job[0]
                if s['roles'][name]!=dict(case=case,variant=mode):continue
                folder=e/'实验'/name;file=book/(name+'.json');ticket=read(file)
                act=e/'实验'/(tag+'_inputs')/(case+'-'+mode+'.bin')
                must(ticket['exit']==0 and len(ticket['hashes'])==4 and
                    all(sha(folder/k)==h for k,h in ticket['hashes'].items()) and sha(act)==s['tapes'][act.name]
                    and np.fromfile(act,dtype='<i4').tolist()==mask,'valid intervention')
                cfg=read(folder/'manifest.json')
                must(cfg['case']==t.spec['case']and cfg['options']['extra']==t.spec['options']['extra']and
                      cfg['options']['tape']['sha']==sha(act),'configuration')
                m,records=inspect_one(folder,act,next(iter(s['versions'].values())),1,len(mask))
                a=records[0];z=decode(a);views.append((a,z))
                stop=t0 if mode.endswith('no_attack')else t.num
                prefix=compare_prefix(a,z,t,trace0,min(a.num,stop))
                must(not m['alarms']and not m['page_growth'],'resource')
                good=a.num>=stop and prefix['ok']and m['finished']and all(z[k][t0]==trace0[k][t0]for k in FIELDS if k!='unity')
                after=endpoint(a,t0,t0+1)
                life=[dict(interval=l-t0,command=int(a('mask')[l]),evading=int(z['evading'][l]),running=int(z['running'][l]),
                      usable=int(z['usable'][l]),hp=float(a('hp')[l]))for l in range(t0-1,min(a.num,t0+6))]
                trial=dict(key=name,receipt=sha(file),measure=m,pre=prefix,ok=good,trajectory=life,immediate=after,
                      at_60=endpoint(a,t0,t0+61),at_180=endpoint(a,t0,t0+181))
                trials.append(trial)
            must(len(views)==2,'repeated arms')
            (u,ru),(v,rv)=views
            same=projection(u,v)
            actual=all(np.array_equal(ru[k],rv[k])for k in FIELDS if k!='unity')
            rep[mode]=dict(projection=same,observed=actual,ok=actual and same['equivalent']and all(b['ok']for b in trials))
            rows[mode]=trials
            print(case,mode,rep[mode]['ok'],trials[0]['immediate'],trials[0]['at_180'])
        report[case]=dict(verified=all(z['ok']for z in rep.values()),comparison=rep,conditions=rows)
    save(e/'核验'/(slug(out)+'.json'),dict(plan=sha(p),report=report,
         scope='Post hoc, one isolated attack and the same recorded suffix. Do not equate a flag with invulnerability or extrapolate to a strategy.'))
if __name__=='__main__':
    if sys.argv[1]=='plan':setup(sys.argv[2],float(sys.argv[3]))
    else:readback(*sys.argv[1:3])
