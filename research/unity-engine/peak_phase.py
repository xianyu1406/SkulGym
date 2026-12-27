"""Localize observed private-commit highs inside one real control, keeping the original loop."""
import struct
import statistics
import math
import numpy as np
from engine_run import *
from build_probe import after,before,replace
FILES=('peak_phase.py','support/PeakPhase.cs.in')
ENVIRONMENT=('LAB_PEAK_PHASE',)
TARGETS=('AgentLink.cs','PeakPhase.cs')
PHASES=('between','sense','plan','journal','frame')
DT=np.dtype([('tick','<i4'),('part','<i4'),('wall','<i8'),('private','<i8'),('high','<i8')])
MIB=2**20

def deploy(name):
    import player_overlay
    player_overlay.deploy(name)
    p=envroot('SKUL_EVIDENCE')/'work'/name/'player_overlay.py'
    must(sha(p)==sha(here/p.name),'adapter source')
    s=before(p.read_text('utf8'),"    elif mode=='motor':",
       "    elif mode=='peaks':\n        import peak_phase as impl\n")
    p.write_text(s,encoding='utf8',newline='\n')
    save(p.parent/'peaks-source.json',dict(original=sha(here/p.name),extension=sha(p),method=sha(Path(__file__))))

def edit(src):
    s=(src/'src/AgentLink.cs').read_text('utf8')
    for j,at in enumerate(('ActorReceipt.Begin(instance,episodeFrame,room);','ActorReceipt.Sensed(s);',
                     'ActorReceipt.Planned(mask,s);','ActorReceipt.Issued();')):
        s=after(s,at,'PeakPhase.Observe(episodeFrame,%d);'%j)
    s=replace(s,'if(command.op=="auto")ActorReceipt.End(episodeFrame,room);',
        'if(command.op=="auto"){ActorReceipt.End(episodeFrame,room);PeakPhase.Observe(episodeFrame-1,4);}')
    end='QueryAudit.Close();ActorReceipt.Close();'
    must(s.count(end)==2,'closure')
    s=s.replace(end,'PeakPhase.Finish(episodeFrame);'+end)
    return {'AgentLink.cs':s.encode('utf8'),'PeakPhase.cs':(here/'support/PeakPhase.cs.in').read_bytes()}

def inputs(e,tag,stage,prior,write):
    method=read(here/'peaks-source.json')
    must(method['extension']==sha(here/'player_overlay.py')and method['method']==sha(Path(__file__)),'sealed')
    old=e/'核验/heap_windows27.json';evidence=read(old)
    must(len(evidence['rows'])==4 and all(z['external_agreement'] for z in evidence['rows'])and
         evidence['review']==sha(e/'核验/heap_world27_resident.json'),'prior private highs')
    note=next((e/'方法').glob('235-*.md'))
    data=dict(basis=sha(old),scope=sha(note),previous=None)
    if stage=='calibrate'and not prior:
        return [(kind,n,variant) for kind,n,arms in [
           ('tree',6000,['baseline','observe','observe','baseline']),
           ('hero',12000,['observe','baseline','baseline','observe'])] for variant in arms],data
    must(stage=='rooms'and prior,'fixed conditions')
    previous=e/'核验'/(slug(prior)+'_peaks.json');reg=read(previous)
    must(reg['technical']and reg['extend']and reg['stage']=='calibrate','before long measurement')
    data['previous']=sha(previous)
    return [(key,36000,'observe')for key in ('castle','mirror','mirror','castle')],data

def switches(s,r,e):
    if s['prior']:
        doc=read(e/'核验'/(slug(s['prior'])+'_peaks.json'))
        must(doc['program']==s['program']and doc['code']==s['methods'],'same diagnostic build')
    must(r['variant']in ('baseline','observe'),'variant')
    return dict(LAB_PEAK_PHASE=r['variant'])

def parse(blob,n,hz):
    must(n>0 and DT.itemsize==32 and len(blob)==24+n*5*DT.itemsize,'record length')
    meta,=struct.unpack_from('<q',blob)
    spent,observations,tail=struct.unpack_from('<qii',blob,len(blob)-16)
    must(meta==hz and hz>0 and spent>=0 and observations==n and tail==0,'closure')
    t=np.frombuffer(blob,offset=8,count=n*5,dtype=DT)
    must(np.array_equal(t['tick'],np.repeat(np.arange(n),5))and
         np.array_equal(t['part'],np.tile(np.arange(5),n)),'complete mark order')
    must(np.all(np.diff(t['wall'])>=0)and np.all(t['private']>0) and
         np.all(t['high']>=t['private'])and np.all(np.diff(t['high'])>=0),'observed values')
    return spent,t

def stat(t,actor,hz):
    a,_,_,labels=actor;n=len(a['tick'])
    must(len(t)==n*5 and np.array_equal(a['tick'],np.arange(n)),'ticks')
    gain=np.diff(t['high'],prepend=t['high'][0])
    # high[i-1] is already at least as large as current[i-1].
    hidden=np.minimum(gain,t['high']-t['private'])
    elapsed=np.diff(t['wall'],prepend=t['wall'][0])/hz
    trans=(a['roomAfter']!=a['room'])|(a['map']==0)
    trans[:-1]|=a['map'][1:]!=a['map'][:-1]
    out={}
    for ix,label in enumerate(PHASES):
        m=t['part']==ix;ids=t['tick'][m];inc=gain[m]
        out[label]=dict(samples=n-(ix==0),wall=float(elapsed[m].sum()),new=float(inc.sum()/MIB),
            absent=float(hidden[m].sum()/MIB),events=int(np.count_nonzero(inc)),
            in_transition=float(inc[trans[ids]].sum()/MIB))
    total=int(t['high'][-1])-int(t['high'][0])
    must(int(gain.sum())==total and sum(x['new']for x in out.values())==total/MIB,'no double counting')
    # Retain all changes over one MiB, plus the largest observations.
    indices=np.flatnonzero(gain>0)
    major=[]
    for j in sorted((int(k)for k in indices),key=lambda k:-int(gain[k])):
        if len(major)>=16 and gain[j]<MIB:break
        v=t[j];i=int(v['tick'])
        major.append(dict(tick=i,phase=PHASES[int(v['part'])],room=int(a['room'][i]),
                 after=int(a['roomAfter'][i]),map=labels[a['map'][i]],changed=bool(trans[i]),
                 added=float(gain[j]/MIB),hidden=float(hidden[j]/MIB),current=float(v['private']/MIB),
                 high=float(v['high']/MIB),elapsed_ms=float(elapsed[j]*1000)))
    return dict(increment=total/MIB,parts=out,major=major,absent=float(hidden.sum()/MIB),
                peak=float(t['high'][-1]/MIB),highest_observed=float(t['private'].max()/MIB),
                at_start=float(t['high'][0]/MIB),wall=float(elapsed.sum()))

def measure(v,f,actor,q):
    m,h,_,_=actor
    path=f/'peak-intervals.bin'
    if v['variant']=='baseline':
        must(not path.exists(),'baseline must not record')
        return dict(active=False)
    spent,rows=parse(path.read_bytes(),len(m['tick']),h)
    result=stat(rows,actor,h);time_s=float(m['end'][-1])/h
    must(0<spent<h*time_s,'timing')
    return dict(active=True,counters=sha(path),body=result,measured=spent/h,ratio=spent/(h*time_s))

def conclude(e,q,rows):
    active=[x for x in rows if x['data']['active']]
    must(len(active)==4,'observer count')
    short=q['stage']=='calibrate';times={};pairs=[]
    for item in active:
        obs=item['data']['body'];outside=item['resources']['peak_private']
        item['data']['external_difference']=outside-obs['peak']
    if short:
        for kind in ['tree','hero']:
            values=[x for x in rows if x['case']==kind]
            must(len(values)==4,'paired')
            for first,last in [values[:2],values[2:]]:
                arms={c['arm']:c['measurement'] for c in (first,last)}
                must(set(arms)=={'observe','baseline'},'arms')
                a,b=arms['observe'],arms['baseline']
                pairs.append(dict(case=kind,speed=a['rate']/b['rate'],cpu=a['cpu']/b['cpu'],p99=a['p99']/b['p99']))
            times[kind]=dict(speed=statistics.geometric_mean(x['speed']for x in pairs if x['case']==kind))
    permitted=short and all(x['measurement']['aligned'] for x in rows) and all(
              x['data']['ratio']<.05 and abs(x['data']['external_difference'])<=32 for x in active)
    return dict(extend=bool(permitted),pairs=pairs,geometric=times,
         scope='Intervals are not allocation owners. The baseline and observer share a diagnostic binary. No timing or launch option is promoted.')
if __name__=='__main__':
    if sys.argv[1]=='deploy':deploy(sys.argv[2])
    else:raise SystemExit('Use a staged player_overlay reader.')
