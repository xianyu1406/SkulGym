"""Read-only phase boundaries for the first projected mismatch in a fixed Unity tape.
This scope does not attempt to predict or restore random draws.
"""
from same_input_panel import *
from first_split import locate
from loop_budget import phases
import csv

def prepare(tag,until,indices=(0,),size=960,pilot=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    panel,old,scenarios=population(e);archive=e/'核验/ui_noagent24a26_edges.json'
    assembly=d/'builds/edgephase26';meta=read(assembly/'engine-only.json')
    must(meta['extension']['atlas']==sha(archive)and meta['program']==sha(assembly/'bin/SkulGym.dll')and
         meta['extension']['source']==sha(here/'support/RandomEdges.cs.in')and time.time()<until<=time.time()+86400,'probe')
    if pilot:
        q=read(e/'核验'/(slug(pilot)+'.json'))
        must(q['all_checked']and q['program']==meta['program']and len(q['trials'])==2,'small probe required')
    else:must(tuple(indices)==(0,)and size==960,'pilot first')
    blocks=[];jobs=[];roles={}
    for j in indices:
        b=scenarios[j];n=min(b['frames'],size);blocks.append(dict(b,requested=n))
        order=['original','geometry']
        if b['assignment']:order.reverse()
        if pilot:order+=order[::-1]
        for i,k in enumerate(order):
            key=slug('%s_%02d_%d'%(tag,j,i));roles[key]=k
            opts=knobs('edgephase26',dict(LAB_PRESENT_PATH=k,LAB_LOOP='1',LAB_SAMPLE_KIND='edges'))
            opts['LAB_EVENTS']='1'
            must(not(e/'实验'/key).exists(),'launch identity')
            jobs.append([key,'--case',b['case'],'--mode','engine','--build','edgephase26','--frames',str(n),'--batch','960','--threads','1',
                  '--extra',json.dumps(opts,separators=(',',':')),'--panel','heldperf','--tape','@runs/'+b['reference']+'/slot01/actions.bin'])
    save(e/'work'/(slug(tag)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
       design=sha(e/'基准/design02.json'),versions={'edgephase26':meta['program']},panel='heldperf',extra_design=sha(panel),
       blocks=blocks,roles=roles,jobs=jobs,source=sha(archive),observer=sha(here/'support/RandomEdges.cs.in'),pilot=pilot,
       purpose='Post-hoc event studies only. Full Unity callbacks, health events, random state copies at input start, Unity phase transitions and completed actions. Count direct RNG differences inside canvas separately from script effects. No strategy execution or game action changes.'))
    print('REGISTERED',len(jobs),[v['requested']for v in blocks])

def decode(m,n,phases,key):
    must(m.ndim==2 and m.shape[1]==8 and len(m)>=2*n and n>0,'edge extent')
    starts=m[m[:,1]==0];ends=m[m[:,1]==2];changed=m[m[:,1]==1]
    must(np.array_equal(starts[:,0],np.arange(n))and np.array_equal(ends[:,0],np.arange(n))and
         len(m)==len(starts)+len(ends)+len(changed)and np.all(np.diff(m[:,0])>=0),'sequence')
    begin=np.flatnonzero(m[:,1]==0);exit=np.flatnonzero(m[:,1]==2)
    must(begin[0]==0 and exit[-1]==len(m)-1 and np.all(exit>=begin+1)and
         np.all(exit[:-1]+1==begin[1:])and np.all((m[:,2:4]>=-1)&(m[:,2:4]<len(phases))),'brackets')
    changes=np.flatnonzero(m[:,1]==1)
    must(np.array_equal(starts[:,4:],key)and np.array_equal(ends[:,4:],m[exit-1,4:])and
         np.all(np.any(m[changes,4:]!=m[changes-1,4:],axis=1)),'state binding')
    gaps=np.flatnonzero(np.any(ends[:-1,4:]!=starts[1:,4:],axis=1))
    events=defaultdict(list);counts=Counter()
    for row in changed:
        source=int(row[2]);name=phases[source]if source>=0 else 'between-stages'
        counts[name]+=1;events[int(row[0])].append((name,tuple(int(z)for z in row[4:])))
    return events,counts,gaps,ends[:,4:]
def clock(slot,t):
    folder=slot/'rng-edges.bin';audit=slot/'rng-check.tsv';stage=slot/'loop-000.tsv'
    times=phases(stage,t.num,t.frequency);labels=list(times['readings'])
    x=np.fromfile(folder,dtype='<i4').reshape(-1,8)
    with audit.open(encoding='utf-8-sig')as f:readout=[{k:int(v)for k,v in r.items()}for r in csv.DictReader(f,delimiter='\t')]
    must(len(readout)==1 and readout[0]['active']==-1 and readout[0]['steps']==t.num and readout[0]['rows']==len(x)and
       readout[0]['samples']>=t.num and readout[0]['changes']==len(x)-2*t.num,'counter closure')
    expected=np.column_stack([t('random'+k)for k in 'ABCD'])
    hist,counts,gaps,ends=decode(x,t.num,labels,expected)
    hits=defaultdict(list);attacks=slot/'events-000.tsv';z=0
    with attacks.open(encoding='utf-8-sig')as f:
        for i,a in enumerate(csv.DictReader(f,delimiter='\t')):
            k=int(a['tick']);must(i==int(a['sequence'])and 0<=k<t.num,'event chronology')
            hits[k].append((a['phase'],a['key'],float(a['value']),int(a['critical']),int(a['rawResult']),tuple(int(a['r'+str(j)])for j in range(4))))
            z+=1
    result=dict(observed=readout[0],records=z,changes=counts,gaps=len(gaps),gap_examples=gaps[:5].tolist(),
       canvas_calls=times['readings']['PostLateUpdate/PlayerUpdateCanvases']['calls'],
       canvas_changes=counts['PostLateUpdate/PlayerUpdateCanvases'],
       material={p.name:sha(p)for p in (folder,audit,stage,attacks)})
    return result,dict(seen=hist,starts=expected,ends=ends,results=hits,trace=t)
def mismatch(a,b):
    t=a['trace'];u=b['trace'];n=min(t.num,u.num)
    visible=locate(t,u)
    def earliest(d,e):return next((j for j in sorted(set(d)|set(e))if j<n and d.get(j)!=e.get(j)),None)
    y=earliest(a['seen'],b['seen']);h=earliest(a['results'],b['results'])
    reaction=[]
    if y is not None:
        v=a['seen'].get(y,[]);w=b['seen'].get(y,[]);z=0
        while z<min(len(v),len(w))and v[z]==w[z]:z+=1
        reaction=[k[z][0]if z<len(k)else 'no further change'for k in (v,w)]
    def index(x):
        p=np.flatnonzero(x)
        return int(p[0])if len(p)else None
    begin=index(np.any(a['starts'][:n]!=b['starts'][:n],axis=1))
    end=index(np.any(a['ends'][:n]!=b['ends'][:n],axis=1))
    return dict(common=n,first_visible=visible['first'],why=visible['where'],start_state=begin,completed_state=end,
        first_recorded_change=y,phase_labels=reaction,first_combat_log=h,earlier_combat=h is not None and (y is None or h<y),
        at_same_update=y is not None and h==y)
def inspect(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p)
    book=e/'work'/(tag+'-receipts');trials=[];edges=[];n=4 if s['pilot']else 2
    must(sha(here/'support/RandomEdges.cs.in')==s['observer']and sha(e/'核验/ui_noagent24a26_edges.json')==s['source']and
         read(book/'protocol.json')['protocol']==sha(p),'registry')
    for j,b in enumerate(s['blocks']):
        data=[]
        for row in s['jobs'][j*n:j*n+n]:
            tag0=row[0];f=book/(tag0+'.json');ticket=read(f);d=e/'实验'/tag0
            must(ticket['exit']==0 and len(ticket['hashes'])==4 and all(sha(d/k)==v for k,v in ticket['hashes'].items()),'receipt')
            tape=e/'实验'/b['reference']/'slot01/actions.bin'
            m=read(d/'manifest.json');q=m['options'];role=s['roles'][tag0]
            must(sha(tape)==b['sha']and q['tape']['sha']==b['sha']and q['extra']==json.loads(row[row.index('--extra')+1])and
                 m['case']==read(e/'基准/heldperf.panel.json')['cases'][b['case']],'stimulus')
            stats,views=inspect_one(d,tape,s['versions']['edgephase26'],1,b['requested'])
            must(len(views)==1 and not stats['alarms']and not stats['page_growth'],'guards')
            sample,signals=clock(d/'slot01',views[0]);data.append((role,signals))
            geometry=draws(d/'slot01',role)
            trials.append(dict(phase=sample,render=geometry,case=b['index'],name=tag0,receipt=sha(f),role=role,n=stats['inputs'],terminal=stats['lanes'][0]['terminal']))
        for a,l in combinations(range(len(data)),2):
            other=mismatch(data[a][1],data[l][1])
            edges.append(dict(case=b['index'],left=a,right=l,arm=data[a][0]if data[a][0]==data[l][0]else'between',**other))
    ok=len(trials)==len(s['jobs'])and all(t['phase']['gaps']==0 for t in trials)
    save(e/'核验'/(slug(out)+'.json'),dict(all_checked=ok,program=s['versions']['edgephase26'],study=sha(p),script=sha(Path(__file__)),
        trials=trials,comparison=edges,scope='Two changes returning to the same state inside a single phase can go undetected. An interval is not an individual call site. No causal or RNG-identity claims beyond the measured boundary.'))
    print('EVIDENCE',ok,len(trials),sum(x['n']for x in trials),sum(q['phase']['gaps']for q in trials),'gaps',sum(q['phase']['canvas_calls']for q in trials),'canvas',sum(q['phase']['canvas_changes']for q in trials),'changed')
    for x in edges[:5]:print(x['case'],x['arm'],x['why'],x['first_visible'],x['phase_labels'],x['first_combat_log'])
if __name__=='__main__':inspect(*sys.argv[1:3])
