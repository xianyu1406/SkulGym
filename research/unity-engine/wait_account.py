"""Post-hoc account of resource waits, GC increments and adjacent long intervals.
Categories overlap. They are timing witnesses, not causal time saved.
"""
from real_capacity_review import *
from async_wait_review import decode
from statistics import fmean
from collections import Counter

def map_transition(flags):
    # Position i denotes the interval from input i to i+1. The map flag
    # belongs to the following tick, not the later user-visible room label.
    pending=(flags&4)!=0
    return pending[:-1]!=pending[1:]
def packet(slot,meta):
    t=Trace(slot);steps=t.num
    transitions=slot/'transitions-000.tsv';requests=slot/'pending-000.bin'
    visits,delays=decode(requests.read_bytes(),steps,t.frequency,len(meta['sequence']),True)
    held=sum(x['seconds']for x in delays if not x['covered'])
    both=sum(x['seconds']for x in delays if x['covered'])
    flags=np.zeros(steps,dtype='<i4');last=0;due=0.;paced=0;late=0;bare=0.
    with transitions.open(encoding='utf-8-sig')as stream:
        for row in csv.DictReader(stream,delimiter='\t'):
            p={k:int(v)for k,v in row.items()}
            a,b=p['from'],p['until']
            must(a==last and a<b<=steps and p['frequency']==t.frequency and p['rate']==60,'phase logs')
            flags[a:b]=p['flags'];last=b
            seconds=p['wait']/p['frequency'];due+=seconds;paced+=p['paced'];late+=p['late']
            if not(p['flags']&4):bare+=seconds
    must(last==steps and math.isclose(bare,held,abs_tol=1e-6) and held+both<=due+1.e-6,'request evidence')
    x=np.diff(t('stamp'))/t.frequency;wall=t.end['wall']
    gc=np.diff(t('gc0'));must(np.all(gc>=0)and wall>=x.sum()-.001,'counter discontinuity')
    hard=x>.045;edge=map_transition(flags);prompt=t('blockedPrompt')[1:]==1
    current=np.diff(t('room'))!=0
    def event(mask):
        return dict(n=int(mask.sum()),elapsed=float(x[mask].sum()),agent=float(t('agentTotal')[:-1][mask].sum()/1.e6))
    return dict(frames=steps,active_s=wall,flush=sha(transitions),poll=sha(requests),meter=sha(slot/'meter-000.f64'),
       pace_s=due,request_s=held,map_s=due-held,map_only_s=due-held-both,common_s=both,paced=paced,late=late,
       unavailable_ticks=int(np.count_nonzero(flags&4)),changes=int(np.count_nonzero(current)),crossings=int(edge.sum()),
       starts=int(t('gc0')[0]),collections=int(gc.sum()),request_checks=sum(len(t)for t in visits.values()),
       event=dict(map_change=event(edge),gc=event(gc>0),label_change=event(current),
         above_45ms=event(hard),at_map=event(hard&edge),at_gc=event(hard&(gc>0)),prompt=event(hard&prompt),
         other=event(hard&~(edge|(gc>0))),lone_gc=event((gc>0)&~edge)),
       heap=heap(slot),logic_s=float(t('delta').sum()),average_step=float(np.mean(x)),tail=float(np.quantile(x,.99)))
def combine(rows):
    z=dict(sessions=len(rows),frames=sum(q['frames']for q in rows))
    for k in ('active_s','pace_s','request_s','map_s','map_only_s','common_s','collections','changes','crossings','logic_s','request_checks','unavailable_ticks'):
        z[k]=sum(q[k]for q in rows)
    z.update(pace_fraction=z['pace_s']/z['active_s'],max_mono=max(v['heap']['high']['monoHeap']for v in rows),
             max_reserved=max(v['heap']['high']['reserved']for v in rows),max_actual=max(v['heap']['high']['allocated']for v in rows),
             max_private=max(v['peak']for v in rows),actual_gc_per10k=z['collections']*10000/z['frames'])
    z['event']={name:{k:sum(r['event'][name][k]for r in rows)for k in ('n','elapsed','agent')}for name in rows[0]['event']}
    return z
def trial(tag,out):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');plan=e/'work'/(slug(tag)+'.json');s=read(plan);meta=d/'builds/financial14/calls.json'
    q=read(meta);file=e/'核验'/(tag+'_report.json');v=read(file)
    must(s['binaries']=={'financial14':q['library']}and not v['problems']and v['study']==sha(plan),'identity')
    archive={};groups=defaultdict(list)
    for r in s['schedule']:
        k=r['label'];f=e/'work'/(tag+'-receipts')/(k+'.verified.json');ev=read(f)
        must(sha(f)==v['verified'][k]and not ev['issues'],'closed')
        for i in range(1,r['slots']+1):
            h=e/'实验'/k/('slot%02d'%i);u=packet(h,q);u['peak']=ev['lanes'][i-1]['private']
            must(u['frames']==ev['lanes'][i-1]['timing']['frames']and u['meter']==ev['stats']['rows'][i-1]['meter'],'measured segments')
            groups[r['setting']].append(u);archive[k+'/'+str(i)]=u
    result0={k:combine(x) for k,x in groups.items()}
    save(e/'核验'/(slug(out)+'.json'),dict(code=sha(Path(__file__)),study=sha(plan),sites=sha(meta),review=sha(file),details=archive,
       total=combine(list(archive.values())),modes=result0,units='Sums of client active seconds. Parallel clients overlap in real time. Latency masks overlap. Wall clock time by cohort is reported separately.'))
    for k,b in result0.items():print(k,b['sessions'],b['frames'],[round(b[j],3)for j in ('active_s','pace_s','request_s','map_s','actual_gc_per10k','max_mono','max_reserved','max_private')])
if __name__=='__main__':trial(*sys.argv[1:3])
