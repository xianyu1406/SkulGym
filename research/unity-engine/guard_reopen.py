"""Resume only the undelivered half; assign new process names, preserve the original comparison."""
from engine_bench import *
from statistics import geometric_mean
from capacity import survey

def extra():
    e=envroot('SKUL_EVIDENCE');q=read(e/'核验/guard_stop26.json')
    v=q['safety'][0];must(v['controls']==0 and v['confirmed_exit']and v['protected'],'previous stop')
    return max(1408,256+64*math.ceil(v['outside_loss_mib']/64))

def qualify(d,e,g,windows,forecast=175,extra_reserve=None):
    reserve=extra()if extra_reserve is None else extra_reserve
    must(reserve>=1408 and len(windows)>=2,'cannot reduce base margin')
    page=windows[0][0]['page_total'];tests=[]
    for group in windows:
        results=[allowance(g,v,[],1,reserve,forecast,e.drive[0])for v in group]
        values=[z['available']for z in group]
        stable=len(values)>=8 and max(values)-min(values)<=384 and all(t['page_total']==page for t in group)
        tests.append(dict(readings=group,decision=results,ok=stable and not any(t['causes']for t in results)))
    return dict(opened=stamp(),permitted=all(v['ok']for v in tests),observations=tests,guard=dataclasses.asdict(g),
         page=page,disk=forecast,supplement=reserve)
def preflight(d,e,frames,check):
    g=Guard();windows=[]
    for i in range(3):
        check()
        windows.append([v['facts']for v in survey(d,e,8,.36,g)['readings']])
    return qualify(d,e,g,windows,needed_disk(frames,960,1,1))

def plan(name,until):
    import guard_cost as old
    e=envroot('SKUL_EVIDENCE');prior=e/'work/runtime_guard26.json';q=read(e/'核验/guard_stop26.json')
    must(here.resolve().is_relative_to(envroot('SKUL_LAB')/'temp')and q['study']==sha(prior)and
          q['eligible_to_resume']==[4,5,6,7]and q['code']==old.guards(),'only interrupted or unissued work')
    s=read(prior);jobs=[]
    for j in q['eligible_to_resume']:
        t=s['schedule'][j].copy();t.pop('label')
        must(t['case']=='hero'and t['file_scope']==old.guards(),'preserved intervention')
        jobs.append(dict(t,prior=j,resume=sha(Path(__file__)),reserve=extra()))
    register(name,jobs,until,'Same hero episode assignments only. No reuse of completed results. Extra preflight and actual-start reserve after a host commit burst.',
       previous=['guard_stop26','response_arms26_review','saveio26'])
def run(tag):
    import guard_cost as old
    e,p,s,_,book=sources(tag,0);d=envroot('SKUL_LAB');book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label']
        must(r['resume']==sha(Path(__file__))and r['reserve']==extra()and r['file_scope']==old.guards(),'controller binding')
        pre=preflight(d,e,r['frames'],lambda:vacancy(s,r))
        save(book/(k+'.entry.json'),dict(pre,hash=sha(p),index=i))
        if not pre['permitted']:print('HELD',i,k,pre['observations'][-1]['decision'][-1],flush=True);return
        vacancy(s,r);print('START',i,k,stamp(),flush=True)
        start=time.perf_counter()
        proc=subprocess.run([sys.executable,'-B','-u',str(here/'guard_cost.py'),'one',tag,str(i)],cwd=here,
             capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,env={k:v for k,v in os.environ.items()if k not in ENV_KEYS})
        h=e/'实验'/k;(book/(k+'.out')).write_bytes(proc.stdout+proc.stderr)
        save(book/(k+'.json'),dict(code=proc.returncode,plan=sha(p),at=stamp(),wall=time.perf_counter()-start,
             hashes={t:sha(h/t)for t in ('safety.json','timing.json','manifest.json','preflight.json')if(h/t).exists()}))
        if proc.returncode:print('INCOMPLETE',i,k,(proc.stdout+proc.stderr)[-400:].decode(errors='replace'));return
        q=old.readout(tag,i);save(book/(k+'.verified.json'),q)
        print('PASS',i,k,round(q['metrics']['measure']['active_hz'],1),q['profile']['requests'],flush=True)
    print('PASS COMPLETE',tag,len(s['schedule']),stamp(),flush=True)
def collect(cold,out):
    import guard_cost as old
    e=envroot('SKUL_EVIDENCE');prior=read(e/'work/runtime_guard26.json');current=read(e/'work'/(cold+'.json'))
    artifacts=[];effects=[]
    for case,key in [('tree','runtime_guard26'),('hero',cold)]:
        data=[]
        for i in range(4):
            z=old.readout(key,i);r=z['command'];f=e/'work'/(key+'-receipts')/(r['label']+'.verified.json')
            must(json.loads(json.dumps(z))==read(f)and r['case']==case,'data drift')
            if case=='hero':
                root=e/'work'/(key+'-receipts');window=read(root/(r['label']+'.entry.json'))
                b=qualify(envroot('SKUL_LAB'),e,Guard(),[t['readings']for t in window['observations']],window['disk'])
                must(b['observations']==window['observations']and b['permitted']and b['supplement']==window['supplement']==extra(),'strengthened guard')
                original=prior['schedule'][r['prior']]
                must(r['prior']==4+i and all(r[k]==v for k,v in original.items()if k!='label'),'no new condition')
            data.append(z);artifacts.append(dict(sample=sha(f),detail=z))
        def measures(selected):
            values=[t for t in data if t['command']['compact']==selected]
            must(len(values)==2,'paired')
            geo=lambda field:geometric_mean(t['metrics']['measure'][field]for t in values)
            return dict(rate=geo('active_hz'),update=geo('inside_update_hz'),outside=geo('control_gap_us'),
               cost=1.e6*sum(t['profile']['seconds']for t in values)/sum(t['profile']['requests']for t in values))
        a=measures(False);b=measures(True);effects.append(dict(case=case,normal=a,new=b,ratio={k:b[k]/a[k]for k in a}))
    save(e/'核验'/(slug(out)+'.json'),dict(observer=sha(Path(__file__)),recovered=sha(e/'work'/(cold+'.json')),interrupted=sha(e/'核验/guard_stop26.json'),
        comparisons=effects,materials=artifacts,scope='Only the observed two periods. No completed original outcome was reissued. All old and new attempts retained, interruption before first command.'))
    print(effects)
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]))
    elif sys.argv[1]=='run':run(sys.argv[2])
    else:collect(*sys.argv[2:4])
