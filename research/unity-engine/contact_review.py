"""Use original hit-event streams to diagnose first contact and roll divergence."""
from time_review import *
import itertools

def proof(slot,episode=0):
    marker=table(slot/('callbacks-%03d.tsv'%episode))
    must(marker,'callback probe not armed')
    return {**marker,'complete':marker['frames']==marker['callbacks']>0 and not any(marker[k]for k in ('missingOrMultiple','late','extra'))}

def events(a):
    with (a.slot/'events-000.tsv').open(encoding='utf-8-sig')as f:
        items=list(csv.DictReader(f,delimiter='\t'))
    for i,row in enumerate(items):
        if 'rawResult'not in row:row['rawResult']=row.pop('accepted')
        must(int(row['sequence'])==i and 0<=int(row['tick'])<a.num,'marker coverage')
        must(row['phase']in ('contact','after','draw_begin','draw_end'),'unknown event')
    return items
def first_conflict(x,y,fields):
    def view(r):return [r[k]for k in fields]if r else None
    for idx,(a,b)in enumerate(itertools.zip_longest(x,y)):
        if view(a)!=view(b):
            return dict(index=idx,ticks=[int(t['tick'])if t else None for t in (a,b)],values=[view(a),view(b)])
    return None
def describe(x,y):
    keys=['tick','phase','key']
    masks=dict(order=keys,roll=keys+['value','critical','rawResult'],unity=keys+['r0','r1','r2','r3'],id=keys+['receiver'])
    return {k:first_conflict(x,y,v)for k,v in masks.items()}
def analyze(table0,tag):
    root=envroot('SKUL_EVIDENCE')
    jobs=read(root/'work'/(slug(table0)+'.json'))['jobs'];out=root/'核验'/slug(tag);out.mkdir()
    per={};rows={};tracks={}
    for job in jobs:
        key=job[0];d=root/'实验'/key/'slot01';t=Trace(d)
        track=events(t);cb=proof(d)
        must(cb['frames']==t.num,'marker count')
        tapetest(t,root/'实验'/job[job.index('--tape')+1][6:])
        per[key]=dict(clock=launch_record(t),callback=cb,events=Counter(s['phase']for s in track))
        rows[key]=track;tracks[key]=t
        print(key,t.num,cb['callbacks'],cb['missingOrMultiple'],dict(per[key]['events']))
    diffs={}
    for name,b in itertools.combinations(rows.keys(),2):
        attr=describe(rows[name],rows[b])
        equal=intrinsic(tracks[name],tracks[b])
        diffs[name+'~'+b]=dict(events=attr,states=equal)
    save(out/'launches.json',per);save(out/'first.json',diffs)
    save(out/'provenance.json',dict(at=stamp(),protocol=sha(root/'work'/(table0+'.json')),analysis=sha(Path(__file__))))
    print('PASS timing source',len(per),'pairs',len(diffs))
if __name__=='__main__':analyze(*sys.argv[1:3])
