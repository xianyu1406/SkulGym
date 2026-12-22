"""Account for boot and memory counter coverage from a local development probe."""
from time_review import *
from collections import defaultdict

def boot(slot):
    with (slot/'launch.tsv').open(encoding='utf-8-sig')as f:
        events=list(csv.DictReader(f,delimiter='\t'))
    must(events[0]['event']=='awake'and events[-1]['event']=='title','title interval')
    start=events[0]
    result=[]
    stamps=np.asarray([float(r['pre'])+float(r['ticks'])/float(r['frequency']) for r in events])
    must((np.diff(stamps)>=0).all(),'timer order')
    for r,t in zip(events,stamps):
        if r['event']!='update':
            result.append(dict(name=r['event'],elapsed=float(t),frame=int(r['unity'])-int(start['unity']),
                fixed=int(r['fixed'])-int(start['fixed']),unscaled=float(r['unscaled']),
                logical=float(r['delta']),capture=int(r['capture']),target=int(r['target'])))
    status=read(slot/'ready.json')
    return dict(milestones=result,boot=status['startup'],last_to_ready=status['startup']-float(stamps[-1]),samples=len(events),
       approximate_first=float(start['pre']),largest_sample_gap=float(np.diff(stamps).max()),frames=result[-1]['frame'],
       fixed=result[-1]['fixed'],unscaled=result[-1]['unscaled'],logical=result[-1]['logical'])
def counters(slot,facts,index=0):
    p=slot/('counters-%03d'%index)
    names=p.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()
    meta=p.with_suffix('.meta').read_text(encoding='utf-8-sig').splitlines()
    table=np.fromfile(p.with_suffix('.i64'),dtype='<i8').reshape(-1,len(names)+2)
    must(len(table)==facts['frames']and (table[:,0]==np.arange(len(table))).all(),'counter coverage')
    profiles={};invalid=[]
    for j,line in enumerate(names):
        name,seen,valid=line.split('\t');data=table[:,j+2]
        reported=data[data>=0]
        if not len(reported)or int(reported.max())==0:invalid.append(name);continue
        must(seen==valid=='True','recorder')
        profiles[name]=dict(valid_samples=len(reported),peak=int(reported.max()),samples=distribution(reported),last=int(reported[-1]))
    return dict(unavailable_or_zero=invalid,counters=profiles,settings=meta[:2],catalog_count=len(meta)-2)

def heap(slot,index=0):
    source=slot/('heap-%03d.tsv'%index)
    if not source.is_file():return {}
    with source.open(encoding='utf-8-sig')as f:items=list(csv.DictReader(f,delimiter='\t'))
    must(items,'heap')
    return {k:dict(start=int(items[0][k]),last=int(items[-1][k]),maximum=max(int(x[k])for x in items))for k in items[0]if k not in ('tick','room')}

def report(tag,series):
    e=envroot('SKUL_EVIDENCE')
    by={}
    for key in series:
        names=read(e/'work'/(slug(key)+'.json'))['jobs']
        for row in names:
            d=e/'实验'/row[0];t=Trace(d/'slot01')
            x=launch_record(t);p=t.slot
            info=dict(measure=x,heap=heap(p))
            if (p/'launch.tsv').exists():info['launch']=boot(p)
            if (p/'counters-000.meta').exists():info['counters']=counters(p,x)
            by[row[0]]=info
            q=info.get('launch',{})
            print(row[0],round(x['hz'],2),round(q.get('boot',0),2),q.get('frames'),list(info.get('counters',{}).get('counters',{})))
    out=e/'核验'/slug(tag);out.mkdir()
    save(out/'samples.json',by);print('PASS launch and counter records',len(by))
if __name__=='__main__':report(sys.argv[1],sys.argv[2:])
