"""Bound managed canvas work in the observed player loop. No disabled components, ticks or callbacks."""
from engine_run import *
from build_probe import make,replace,after,before
from build_cadence import rewrite
from build_wait_probe import make_poll
from loop_budget import modes,phases
from time_review import Trace
from service_review import service
from fidelity import tapetest
from split_review import delivery
from confirm_review import summarized
from block_review import interval
from session_health import lane
from collections import Counter,defaultdict
import csv

SITES=(
 ('UnityEngine.Canvas','SendPreWillRenderCanvases','',False),('UnityEngine.Canvas','SendWillRenderCanvases','',False),
 ('UnityEngine.UI.CanvasUpdateRegistry','PerformUpdate','',False),('UnityEngine.UI.ClipperRegistry','Cull','',False),
 ('UnityEngine.UI.LayoutRebuilder','Rebuild','UnityEngine.UI.CanvasUpdate',False),
 ('UnityEngine.UI.Graphic','Rebuild','UnityEngine.UI.CanvasUpdate',False),
 ('UnityEngine.UI.Graphic','UpdateGeometry','',False),('UnityEngine.UI.Graphic','UpdateMaterial','',False),
 ('UnityEngine.UI.Image','OnPopulateMesh','UnityEngine.UI.VertexHelper',True),
 ('UnityEngine.UI.Text','OnPopulateMesh','UnityEngine.UI.VertexHelper',True),
 ('UnityEngine.UI.RectMask2D','PerformClipping','',False),
 ('TMPro.TMP_UpdateManager','DoRebuilds','',False),('TMPro.TextMeshProUGUI','Rebuild','UnityEngine.UI.CanvasUpdate',False),
 ('TMPro.TextMeshProUGUI','OnPreRenderCanvas','',False),('TMPro.TextMeshProUGUI','GenerateTextMesh','',True),
 ('TMPro.TextMeshProUGUI','UpdateMaterial','',False))
KEY='PostLateUpdate/PlayerUpdateCanvases'
def emit():
    code=(here/'support/CanvasCost.cs.in').read_text('utf8')
    startup=[];wrappers=[]
    for i,(name,method,kind,readback)in enumerate(SITES):
        code0='new Type[]{typeof('+kind+')}'if kind else'Type.EmptyTypes'
        startup.append(f'            Bind(h,{i},"{name}","{method}",{code0});')
        argument='Component __instance,'if readback else''
        probe=f'if(__state!=0)Sample({i},__instance);'if readback else''
        wrappers.append('        static void Begin%d(%sout long __state){__state=Begin(%d);%s}'%(i,argument,i,probe))
        wrappers.append('        static void End%d(long __state){End(%d,__state);}'%(i,i))
    return code.replace('__TOTAL__',str(len(SITES))).replace('__REGISTER__','\n'.join(startup)).replace('__METHODS__','\n'.join(wrappers))
def append(folder,z):
    make_poll(folder,z);f=folder/'src'
    (f/'CanvasCost.cs').write_text(emit(),encoding='utf8',newline='\n')
    rewrite(f/'AgentLink.cs',lambda s:after(s,'InputCheck.Install(patches);','CanvasCost.Register(patches);'))
    def track(s):
        s=after(s,'            if(!record)return;', '\n            CanvasCost.Move(next);')
        s=after(s,'            if(option!="1")return;', '\n            CanvasCost.Start(root,index);')
        s=after(s,'                    entries.Add(Marker(id));', 'CanvasCost.Stage(id,names[id]);')
        return after(s,'            record=false;prior=-1;','CanvasCost.Close();')
    rewrite(f/'LoopProbe.cs',track)
def build(name,prior,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');ref=d/'builds'/slug(prior)
    data=e/'核验'/(slug(inventory)+'.json');original=read(ref/'manifest.json')
    must(sha(data)==read(ref/'calls.json')['source']and sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll')==read(data)['program'],'program')
    b=make(slug(name),lambda folder:append(folder,read(data)))
    spec=read(b/'manifest.json')
    changed=sorted(k for k,v in spec['sources'].items()if v!=original['sources'].get(k))
    must(changed==['AgentLink.cs','CanvasCost.cs','LoopProbe.cs']and set(original['sources'])<=set(spec['sources']),'changes')
    save(b/'view.json',dict(reference=original['dll'],modified=changed,source=sha(Path(__file__)),
         canvas=sha(here/'support/CanvasCost.cs.in'),program=spec['dll'],sites=SITES))
def settings(marker):
    return dict(modes(True),LAB_CANVAS_AUDIT='1'if marker else'0')
def plan(tag,name,scope,until,previous=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');p=d/'builds'/slug(name)/'view.json';item=read(p)
    must(item['source']==sha(Path(__file__))and item['program']==sha(p.parent/'bin/SkulGym.dll')and time.time()<until<=time.time()+86400,'scope')
    plan0=e/'work/maincost25.json';g=read(plan0)['groups'];jobs=[];roles={};inputs={};blocks=[];approval=None
    if scope=='pilot':
        cases=[('tree',2400,None,[1])]
    elif scope=='detail':
        q=e/'核验'/(slug(previous)+'.json');z=read(q)
        must(z['scope']=='pilot'and z['program']==item['program']and z['observations_complete'],'prior test')
        approval=sha(q)
        cases=[(b['case'],b['n'],b['tape'],[0,1,1,0]if i%2==0 else[1,0,0,1])for i,b in enumerate(g[:4])]
        cases+=[('castle',120000,None,[1]),('mirror',72000,None,[1])]
    else:raise ValueError('purpose')
    for i,(case,n,source,order)in enumerate(cases):
        names=[]
        for j,on in enumerate(order):
            k=slug(f'{tag}_{i}_{j}');names.append(k);roles[k]=bool(on)
            r=[k,'--build',name,'--mode','full'if source else'auto','--case',case,'--frames',str(n),'--batch','960','--threads','1',
              '--extra',json.dumps(settings(on),separators=(',',':'))]
            if source:
                raw=source+'/slot01/actions.bin';v=e/'实验'/raw
                must(sha(v)in read(plan0)['input_sha'].values(),'same tape')
                r+=['--tape','@runs/'+raw];inputs[k]=sha(v)
            jobs.append(r)
        blocks.append(dict(case=case,n=n,source=source,names=names))
    data=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
       versions={name:item['program']},jobs=jobs,roles=roles,design=sha(e/'基准/design02.json'),scope=scope,diagnostic=sha(p),prior=approval,
       audit={k:sha(here/k)for k in ('canvas_probe.py','support/CanvasCost.cs.in','loop_budget.py','service_review.py','split_review.py')},
       groups=blocks,input_sha=inputs,purpose='Within PlayerUpdateCanvases observe original managed operations with timing only. Compare loop-only versus extra markers on matched controls, then inspect autonomous starts. Do not change render flags, event results, animation, input or physics. Unassigned time may include native operations and unmanaged waits.')
    save(e/'work'/(slug(tag)+'.json'),data)
    print('FROZEN',scope,len(jobs))
def amounts(path,loop,frequency):
    with path.open(encoding='utf8')as f:
        rows=[{k:(x if k=='method'else int(x))for k,x in v.items()}for v in csv.DictReader(f,delimiter='\t')]
    must([r['method']for r in rows]==[a+'.'+b for a,b,_,_ in SITES],'managed coverage')
    q=loop['readings'][KEY];issues=[]
    for r in rows:
        if r['errors']or r['depth']or r['windows']!=q['calls']or r['frequency']!=frequency or r['stage']<0 or not 0<=r['own']<=r['inclusive']:
            issues.append(r['method'])
    seconds=sum(r['own']for r in rows)/frequency
    if not seconds or seconds>q['total_s']:issues.append('coverage')
    return dict(code=sha(path),raw=rows,managed_s=seconds,remaining_s=q['total_s']-seconds,problems=issues)
def review(key,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    must(all(sha(here/k)==v for k,v in s['audit'].items()),'method')
    issues=[];pairs=[];measure={};group=next(iter(s['versions'].values()));order=set()
    for g in s['groups']:
        tape=g['source'];sets=defaultdict(list)
        for key0 in g['names']:
            root=e/'实验'/key0;h=root/'slot01';t=Trace(h);kind=s['roles'][key0];v=t.spec['options']
            must(v['extra']==settings(kind)and v['case']==g['case']and v['frames']==g['n'],'treatment')
            if tape:
                f=e/'实验'/tape/'slot01/actions.bin'
                must(sha(f)==s['input_sha'][key0],'original commands');tapetest(t,f)
            else:must(not t.facts()['checks']['proposed_diff'],'autonomous')
            x,_=service(root);health=lane(h,1,False);ed=delivery(t)
            must(x['callback_count']==t.num and x['programs']==[group],'observer program')
            z=phases(h/'loop-000.tsv',t.num,t.frequency);order.add(z['order'])
            a=amounts(h/'canvas.tsv',z,t.frequency)if kind else None
            if ((a and a['problems'])or x['resources']['pressure']or x['sentinels']['query_faults']or
                 any(val for k,val in ed.items()if not k.startswith('raw_'))or health['metrics']['stalled']):issues.append(key0)
            measure[key0]=dict(n=t.num,mode=v['mode'],case=v['case'],terminal=t.end['terminal'],frame_end=x['callback_count'],checks=ed,
                rate=x['effective_active_hz'],seconds=x['wall_active'],stage=z['readings'][KEY],loop_source=z['source'],
                pressure=x['resources']['pressure'],details=a,exception=health['types'])
            sets[kind].append(t)
        if tape:
            n=min(t.num for rows in sets.values()for t in rows)
            def prefix(flag):return statistics.geometric_mean(n*t.frequency/(t('endstamp')[n-1]-t('stamp')[0])for t in sets[flag])
            pairs.append(dict(case=g['case'],common=n,ratio=prefix(True)/prefix(False),states=[summarized(i,j)for i in sets[False]for j in sets[True]]))
    must(len(order)==1,'loop order')
    stats={}
    for role in ('auto','full'):
        a=[r for r in measure.values()if r['mode']==role and r['details']]
        if not a:continue
        seconds=sum(r['seconds']for r in a);stage=sum(r['stage']['total_s']for r in a);measured=sum(r['details']['managed_s']for r in a)
        counters=defaultdict(Counter)
        for r in a:
            for line in r['details']['raw']:
                counters[line['method']].update({k:line[k]for k in ('sampled','noCullFlag','canCullTransparent','alphaZero','calls')})
                for k in ('own','inclusive'):counters[line['method']][k+'_s']+=line[k]/line['frequency']
        stats[role]=dict(seconds=seconds,inputs=sum(v['n']for v in a),window_s=stage,measured_s=measured,other_s=stage-measured,methods=counters)
        print(role,round(stage,4),round(measured,4),sorted([(round(v['own_s'],4),k)for k,v in counters.items()],reverse=True)[:6])
    save(e/'核验'/(slug(out)+'.json'),dict(registered=sha(p),observations=measure,scope=s['scope'],program=group,stats=stats,issues=issues,
        pairs=pairs,observer_ratio=interval([v['ratio']for v in pairs])if pairs else None,observations_complete=not issues,
        conclusions='Instrumented windows are not removable costs. Conditional renderer sampling, not proof of vertex transparency or visibility. Native callbacks and scheduling remain unassigned.'))
    print('COVERAGE',len(measure),'unqualified',issues)
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':build(*a[2:5])
    elif a[1]=='plan':plan(a[2],a[3],a[4],float(a[5]),*a[6:7])
    else:review(*a[1:3])
