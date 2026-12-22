"""Audit exact identity and ordering of candidate queries without accepting a result."""
from time_review import *
from contact_review import proof

def measure(path,freq):
    by={}
    with path.open(encoding='utf-8-sig')as f:
        for row in csv.DictReader(f,delimiter='\t'):
            if row['reset']=='1':continue
            box=by.setdefault(row['kind'],dict(count=0,unequal=0,missing=0,extra=0,misordered=0,oracle=[],index=[],examples=[],largest=0))
            box['count']+=1;box['largest']=max(box['largest'],int(row['pool']))
            if row['same']=='0':
                box['unequal']+=1
                if len(box['examples'])<8:box['examples'].append([int(row[k])for k in ('frame','room','oracle','candidate')])
            box['missing']+=int(row['missing']);box['extra']+=int(row['extra'])
            box['misordered']+=int(row['order']!='0'and row['missing']==row['extra']=='0')
            box['oracle'].append(1e6*int(row['original_ticks'])/freq)
            box['index'].append(1e6*int(row['candidate_ticks'])/freq)
    must(set(by)=={'shots','actors','props'},'incomplete audit')
    for obj in by.values():
        for k in ('oracle','index'):obj[k]=distribution(np.asarray(obj[k]))
    return by
def review(label,protocol):
    root=envroot('SKUL_EVIDENCE')
    tests=read(root/'work'/(slug(protocol)+'.json'))
    data={};total={};items=Counter()
    for row in tests['jobs']:
        tag=slug(row[0]);p=root/'实验'/tag/'slot01'
        t=Trace(p)
        must(t.spec['options']['extra'].get('LAB_INDEX')=='audit','unobserved alternative')
        checks=measure(p/'index-000.tsv',t.frequency)
        data[tag]=dict(facts=launch_record(t),queries=checks,callback=proof(p)if(p/'callbacks-000.tsv').exists()else None)
        for key,result in checks.items():
            for name in ('count','unequal','missing','extra','misordered'):
                total.setdefault(key,Counter())[name]+=result[name]
            for name in ('index','oracle'):
                items[key+'/'+name]+=result[name]['mean']*result['count']
        print(tag,t.num,t.end['terminal'],[(k,x['count'],x['unequal'])for k,x in checks.items()])
    out=root/'核验'/slug(label);out.mkdir()
    save(out/'panels.json',data)
    frames=sum(q['facts']['frames']for q in data.values())
    save(out/'summary.json',dict(total=total,frames=frames,mean_us_per_frame={k:v/frames for k,v in items.items()},protocol=sha(root/'work'/(protocol+'.json'))))
    print('PASS audit read',frames,dict(total))
if __name__=='__main__':review(sys.argv[1],sys.argv[2])
