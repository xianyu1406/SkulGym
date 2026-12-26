"""Read-only, bounded offline verification of a stage release. No game or third-party packages.
The ordinary check verifies the indexed documents and known denominators. Optional
payload verification streams all reported meters, manifests and monitor receipts.
"""
from pathlib import Path
from collections import Counter
import json,hashlib,csv,re,sys,argparse

def require(ok,why):
    if not ok:raise ValueError(why)
def text(p):return json.loads(p.read_bytes())
def local(base,key):
    require(isinstance(key,str)and key and '\\'not in key and ':'not in key and
            all(k not in ('','.','..')for k in key.split('/')),'unexpected relative path')
    target=base/key
    require(target.resolve()==target and target.is_file()and target.is_relative_to(base),'missing or redirected '+key)
    return target
def name(x):
    require(type(x)is str and re.fullmatch('[a-z][a-z0-9_-]{0,69}',x),'invalid label')
    return x
def digest(p,check=None):
    d=hashlib.sha256()
    start=p.stat()
    with p.open('rb')as f:
        while buf:=f.read(1024*1024):
            if check:check()
            d.update(buf)
    end=p.stat()
    require((start.st_size,start.st_mtime_ns,start.st_ino)==(end.st_size,end.st_mtime_ns,end.st_ino),'file changed while checking')
    return d.hexdigest()
def verify(index,deep=False,check=None):
    index=index.resolve();root=index.parent
    doc=text(index);items=doc['files'];token=doc['token'];s=name(doc['snapshot'])
    require(doc['version']==1 and re.fullmatch('[0-9]{2,4}',token),'index format')
    def get(k):
        require(k in items,'unindexed '+k)
        return local(root,k)
    def info(k):return text(get(k))
    def check_sum(k):
        p=get(k);v=items[k]
        require(p.stat().st_size==v['bytes']and digest(p,check)==v['sha256'],'digest '+k)
    for k in items:check_sum(k)
    b=doc['report'];metadata=info(b[:-5]+'.sources.json')
    require(b.endswith('.html')and metadata['report']==items[b]['sha256'],'book')
    for k,v in metadata['data'].items():require(items[k]['sha256']==v,'report source '+k)
    files=info('基准/'+name(doc['driver'])+'/manifest.json')
    require(files['git_base']==doc['commit'],'archive revision')
    for k,v in metadata['code'].items():require(v==files['files']['tools/'+k],'book program '+k)
    require(files['files']['tools/verify_stage.py']==items[doc['reader']]['sha256'],'release checker')
    path='成本/'+s+'/';summary=info(path+'summary.json')
    require(not summary['active_at_open']and summary['table']==items[path+'attempts.csv']['sha256'],'cost closure')
    a=info('核验/closure'+token+'.json');l=info('核验/link'+token+'.json');u=info('核验/rollup'+token+'.json')
    inputs='核验/delivery'+token+'/'
    scan=info(inputs+'verification.json');inputs_table=get(inputs+'per-episode.json')
    require(a['source']==l['summary']==u['cost']==items[path+'summary.json']['sha256'],'cross-study snapshot')
    require(s==a['cut']==l['cut']==scan['ledger']and not l['unresolved'],'incomplete code history')
    require(u['delivery']==digest(inputs_table,check),'raw delivery references')
    episodes=text(inputs_table)
    require(len(episodes)==scan['attempts_with_meter']and sum(len(q)for q in episodes.values())==scan['traces'],'stream and case denominators')
    require(sum(a['sampled_peak'].values())==summary['closed']and sum(a['observed_processes'].values())==a['totals']['samples'],'measured concurrency')
    with get(path+'attempts.csv').open(encoding='utf-8-sig',newline='')as f:rows=list(csv.DictReader(f))
    labels={name(q['tag']):q for q in rows};receipts=scan['receipts']
    records={name(r['label']):r for r in l['rows']}
    require(len(rows)==len(labels)==len(records)==len(l['rows'])==summary['closed']and
            labels.keys()==records.keys()==receipts.keys(),'case set')
    require(sum(int(q['admissions'])for q in rows)==a['totals']['admissions']==summary['admitted']and
            sum(int(q['closed'])for q in rows)==a['totals']['clean_exits']==summary['clean_exits'],'clients')
    require(Counter(q['status']for q in rows)==a['classification']==summary['counter'],'status coverage')
    require(all(labels[k]['safety']==r['safety']and int(labels[k]['admissions'])==r['active']and labels[k]['status']==r['status']
                for k,r in records.items()),'receipt identities')
    package=info(doc['package_proof'])
    require(package['zip']==items[doc['package']]['sha256']and package['confirmed'],'portable build')
    state=info(doc['integrity'])
    require(state['plugins_removed']and state['held']==info('基准/controller.json')['legacy_stop']and
            not any(v['changes']for v in state['verified'].values()),'freeze record')
    report=dict(commit=doc['commit'],files=len(items),sections=metadata['sections'],attempts=len(rows),
         admitted=summary['admitted'],clean=summary['clean_exits'],raw_rows=u['totals']['metered'],
         protected_exits=a['totals']['forcibly_ended'],integrity_alerts=a['totals']['save_or_binary_alerts'],
         phase='instruments and documents',index=digest(index))
    if not deep:return report
    counters=Counter()
    for k,ref in receipts.items():
        if (root/'STOP').exists():raise InterruptedError('manual stop')
        record=records[k];folder='实验/'+k+'/'
        def experiment(key):return local(root,folder+key)
        receipt=local(root,'核验/'+name(doc['cache'])+'/'+k+'.json')
        require(digest(receipt,check)==ref,'cached digest '+k);q=text(receipt)
        safe=experiment('safety.json')
        require(q['safety']==record['safety']==digest(safe,check),'safety '+k)
        require(digest(experiment('resources.jsonl'),check)==text(safe)['resources']==labels[k]['resource_digest'],'resource '+k)
        for field in ('manifest','preflight'):
            if record[field]:require(digest(experiment(field+'.json'),check)==record[field],field+' '+k)
        actual=sorted((root/folder).glob('slot*/admission.json'))
        require([text(experiment(p.parent.name+'/admission.json'))['dll']for p in actual]==record['programs'],'assembled program '+k)
        located={p.relative_to(root/folder).as_posix()for p in (root/folder).glob('slot*/meter-*.f64')}
        require(located==set(q['items']),'meter inventory '+k)
        for filename,x in q['items'].items():
            z=x['seal'];p=experiment(filename)
            require(digest(p,check)==z['meter']and digest(experiment(filename[:-4]+'.layout'),check)==z['layout'],'measurement '+k)
            counters['f64_bytes']+=p.stat().st_size
            counters['streams']+=1;counters['ticks']+=x['basic']['n']
        counters['receipts']+=1
        if counters['receipts']%200==0:print('VERIFIED',dict(counters),flush=True)
    require(counters['ticks']==u['totals']['metered'],'raw frame sum')
    report['phase']='including all observed meter bytes';report['raw']=dict(counters)
    return report
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('index',type=Path,nargs='?',default=Path(__file__).resolve().parent/'阶段证据索引.json')
    a.add_argument('--deep',action='store_true',help='stream all indexed game measurement files and resource receipts')
    a.add_argument('--expected',help='optional separately saved SHA-256 value of the index')
    x=a.parse_args()
    if x.expected:require(digest(x.index)==x.expected,'unexpected index digest')
    print(json.dumps(verify(x.index,x.deep),ensure_ascii=False,sort_keys=True))
