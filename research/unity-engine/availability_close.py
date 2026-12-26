"""Read-only historical assembly of complete blocks, with separate pre-READY failure costs.
The frozen analysis is reused. Never replace a launch that could have consumed a control.
"""
from engine_run import *
from availability_trial import examine,methods,config
from collections import Counter
import copy
def receipts(key):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');v=read(p)
    h=e/'work'/(key+'-receipts')
    must(sha(p)==read(h/'protocol.json')['protocol']and v['audit']==methods(),'registration')
    def read_out(k):
        f=h/(k+'.json')
        if not f.exists():
            must(not(e/'实验'/slug(k)).exists(),'open or unmanaged attempt')
            return None
        z=read(f);d=e/'实验'/slug(k)
        must(z['label']==k and all(sha(d/m)==a for m,a in z['hashes'].items())and 'safety.json'in z['hashes'],'changed receipts')
        safe=read(d/'safety.json')
        must(sha(d/'resources.jsonl')==safe['resources']and all(safe[q]for q in ('no_clients','original_binaries_unchanged','save_unchanged')),'integrity')
        if not z['exit']:
            must(not safe['faults']and safe['admissions']==1 and 'timing.json'in z['hashes'],'incomplete discharge')
            return dict(status='executed',proof=sha(f),n=read(d/'timing.json')['frames'])
        s=d/'slot01'
        absent=['ready.json','meter-000.f64','meter-000.jsonl.gz','sample-000','actions.bin','e000','budget.tsv']
        must(not any((s/n).exists()for n in absent)and not(d/'timing.json').exists(),'may have received control')
        traces=[json.loads(t)for t in(d/'resources.jsonl').read_bytes().splitlines()]
        phases=sorted({r['phase']for t in traces for r in t.get('processes',{}).values()})
        must(safe['admissions']==1 and phases==['boot']and (s/'exit.json').is_file()and read(s/'exit.json')['profile_same'],'failure after boot')
        must(any('commit_burst'in v['why']for v in safe['faults']),'unexpected fault')
        return dict(status='interrupted_before_ready',proof=sha(f),n=0,phase=phases,elapsed=z['wall'],reason=safe['faults'][0],
            exit=read(s/'exit.json'),pressure=sum(bool(t['pressure'])for t in traces),resource=sha(d/'resources.jsonl'),
            minimum={k:min(v[k]for v in traces)for k in ['available','free','system_disk','gpu_free']})
    out={j[0]:read_out(j[0])for j in v['jobs']}
    return v,out
def continuation(key,tag):
    e=envroot('SKUL_EVIDENCE');v,prior=receipts(key);path=e/'work'/(slug(tag)+'.json')
    must(not path.exists()and time.time()<v['until'],'unused continuation name')
    jobs=[];roles={};inputs={};mapping={}
    must(sum(1 for r in prior.values()if r and r['status']=='interrupted_before_ready')==1,'one witnessed interruption')
    for i,job in enumerate(v['jobs']):
        k=job[0];r=prior[k]
        if r and r['status']=='executed':continue
        name=slug(f'{tag}_{i}');mapping[name]=k
        must(not(e/'实验'/name).exists(),'overlapping names')
        jobs.append([name,*job[1:]]);inputs[name]=v['input_sha'][k];roles[name]=v['roles'][k]
    z={k:v[k]for k in ['until','driver','capacity','guard','design','versions','panel','extra_design','audit','parent']}
    z.update(issued=stamp(),interruption=sha(e/'work'/(key+'.json')),jobs=jobs,roles=roles,input_sha=inputs,correspondence=mapping,
       history=prior,author=sha(Path(__file__)),purpose='Retain the pre-READY cancellation. Only the remaining prescribed inputs, in the same order. One cold client at a time. No change to game, clock, tape, actor or normal resource protection. Never reissue a previously controlled input window.')
    save(path,z)
    print('NOT YET LAUNCHED',len(jobs),'assigned',len(v['jobs']))
def assemble(key,tag,output,additional=None):
    e=envroot('SKUL_EVIDENCE');v,raw=receipts(key)
    active={k:k for k,z in raw.items()if z and z['status']=='executed'}
    receipts_map={key:raw};original={j[0]:j for j in v['jobs']}
    if additional:
        a,recovered=receipts(additional)
        must(a['history']==raw and a['interruption']==sha(e/'work'/(key+'.json'))and a['author']==sha(Path(__file__)),'provenance')
        must(all(a[z]==v[z]for z in ('driver','capacity','guard','versions','audit','panel','extra_design','parent','design')),'scenario drift')
        must(list(a['correspondence'][j[0]]for j in a['jobs'])==[u for u in original if u not in active],'remaining workload')
        for j in a['jobs']:
            name=j[0];target=a['correspondence'][name];x=recovered[name]
            must(target not in active and j[1:]==original[target][1:] and a['roles'][name]==v['roles'][target]and
                 a['input_sha'][name]==v['input_sha'][target],'treatment drift')
            if x and x['status']=='executed':active[target]=name
        receipts_map[additional]=recovered
    p=copy.deepcopy(v);p.update(jobs=[],roles={},input_sha={},summary_only=True,original_protocol=sha(e/'work'/(key+'.json')),attempts=receipts_map)
    missing={};complete=[]
    for case,item in v['selection'].items():
        tasks=item['assignments']
        unobserved=[x for x in tasks if x not in active]
        if unobserved or not tasks:
            missing[case]=dict(not_completed=unobserved,completed=[x for x in tasks if x in active],eligible=bool(tasks))
            p['selection'][case]['assignments']=[]
        else:
            complete+=tasks
            p['selection'][case]['assignments']=[active[x]for x in tasks]
    for k,j in original.items():
        if k not in complete:continue
        name=active[k]
        p['jobs'].append([name,*j[1:]]);p['roles'][name]=v['roles'][k];p['input_sha'][name]=v['input_sha'][k]
    p['missing']=missing;p['extension']=additional
    p['assignment_reconstruction']=dict(assigned=len(v['jobs']),executed=len(active),in_complete_blocks=len(complete),
        started=sum(v is not None for m in receipts_map.values()for v in m.values()),
        unissued=len(original)-len(active),attempts=len(receipts_map))
    save(e/'work'/(slug(tag)+'.json'),p)
    print('RECONSTRUCTION',p['assignment_reconstruction'],list(missing),flush=True)
    examine('ready_source25',tag,output)
if __name__=='__main__':
    a=sys.argv
    if a[1]=='continue-plan':continuation(a[2],a[3])
    else:assemble(*a[1:5])
