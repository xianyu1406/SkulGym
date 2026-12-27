"""Split a withheld (unstarted) matrix into case-specific arms, preserving each ordering.
No modifications of the driver or the profiles. Never merge the timing windows across arms.
"""
from pathlib import Path
from launch_impact import sha,must,read,paired
import sys,os,json
def driver(folder,digest):
    d=Path(os.environ['SKUL_LAB']);root=d/'temp'/folder;idx=root/'group-control.json'
    must(root.resolve()==root and root.parent==d/'temp'and sha(idx)==digest,'separate driver')
    control=read(idx)
    for k,hashes in control['files'].items():
        f=root/k
        must(f.parent==root and f.resolve()==f and sha(f)==hashes[1],'driver change')
    sys.path.insert(0,str(root))
    import phase_matrix as m
    must(m.here==root and m.guard_code()==digest,'profile path')
    return m
def evidence(m,base,case,stopped):
    e=m.envroot('SKUL_EVIDENCE');w=e/'work'
    m.slug(base);m.slug(stopped)
    proposal=w/(base+'.json');hold=w/(stopped+'.json');ref=read(hold);v=read(proposal)
    must(not ref['accepted']and ref['protocol']==sha(proposal)and not(w/(base+'-receipts')).exists()and
         set(r['label']for r in v['schedule'])=={c[0]for c in ref['probes']}and
         any(min(item[1:])<0 for item in ref['probes']),'unissued only')
    must(v['methods']==m.methods()and v['topology']==m.layout()and
         all(sha(e/'核验'/(m.slug(k)+'.json'))==h for k,h in v['previous'].items())and
         all(not(e/'实验'/r['label']).exists()for r in v['schedule']),'previous receipts')
    unlabel=lambda s:[{k:q for k,q in r.items()if k!='label'}for r in s]
    must(case in ('tree','hero')and unlabel(v['schedule'])==m.matrix(8),'planned order')
    group=[t for t in v['schedule']if t['case']==case]
    must(len(group)==4 and len({m.validate_profile(v,r)[0].instance for r in group})==1,'same stage')
    bound=dict(controller=m.guard_code(),protocol=sha(next((e/'方法').glob('194-*.md'))),mother=sha(proposal),
        memory=sha(e/'核验/grouped_phase27.json'),precheck=sha(hold),
        origin=[r['label']for r in group],case_name=case,
        revision={f:sha(Path(__file__).resolve().parent/f)for f in ('phase_partition.py','launch_impact.py')})
    return e,v,unlabel(group),bound
def plan(m,base,stopped,prefix):
    e=m.envroot('SKUL_EVIDENCE');tags=[m.slug(prefix+'_'+c)for c in ('tree','hero')]
    dst=e/'work'/(m.slug(base)+'.separated.json')
    must(not dst.exists()and not any((dst.parent/(k+'.json')).exists()for k in tags),'issued once')
    proof={}
    for tag,case in zip(tags,('tree','hero')):
        e,v,units,record=evidence(m,base,case,stopped)
        m.register(tag,units,v['until'],'Case-specific, fixed inputs. Earlier strict resource forecast retained intact.',
            previous=list(v['previous']))
        proof[tag]=dict(**record,plan=sha(e/'work'/(tag+'.json')))
    m.save(dst,dict(base=base,stopped=stopped,cases=proof,at=m.stamp()))
    print('ISSUED',sha(dst),tags)
def check(m,base,tag):
    e=m.envroot('SKUL_EVIDENCE');w=e/'work';index=w/(m.slug(base)+'.separated.json');q=read(index)
    card=q['cases'][m.slug(tag)]
    _,v,units,record=evidence(m,base,card['case_name'],q['stopped'])
    p=w/(tag+'.json');s=read(p)
    must(card==dict(**record,plan=sha(p))and s['until']==v['until']and
        all(s[k]==v[k]for k in ('engine','design','methods','binaries','manifests','controller','previous','topology','envelopes'))and
        [{k:q for k,q in r.items()if k!='label'}for r in s['schedule']]==units,'copy')
    for r in s['schedule']:m.validate_profile(s,r)
    return e,s,card,index
def review(m,base,tag):
    e,s,card,index=check(m,base,tag);raw=e/'核验'/(tag+'_report.json')
    if not raw.exists():a=m.review(tag)
    else:
        a=read(raw)
        for i,job in enumerate(s['schedule']):
            f=e/'work'/(tag+'-receipts')/(job['label']+'.verified.json')
            must(read(f)==json.loads(json.dumps(m.examine(tag,i)))and sha(f)==a['runs'][i]['sha'],'previous reading')
    data=[];supported=a['approved_for_comparison']
    for r,z in zip(s['schedule'],a['runs'],strict=True):
        g,extra,title=m.validate_profile(s,r);n=r['slots'];v=z['measurements'];low=v['reserve']
        must(z['signature']==m.signature(r)and z['profile']==card['case_name']and r['label']==z['label'],'exposure')
        safe=(v['peak']<g.ceiling and not v['page_growth']and not v['alarms']and v['finished']and
            v['callbacks']==v['inputs']==v['steps']==n*r['frames']and len(z['against_reference'])==n and
            all(t['equivalent']for t in z['against_reference'])and low['available']>=g.commit+2752 and
            low['free']>=g.ram+2752 and low['system_disk']>=g.sys_disk and low['gpu_free']>=g.gpu)
        supported&=bool(safe)
        data.append(dict(case=z['profile'],width=n,depth=r['depth'],**{k:v[k]for k in
            ('steps','active','inclusive','rate','cold','cpu_per10k','p99','peak','aggregate_peak')}))
    result=paired(data)if supported else None
    approved=bool(supported and result['ratios']['rate']>=.88 and result['ratios']['cold']>=1.05)
    answer=dict(assignment=sha(index),tag=tag,registration=card,trace=sha(raw),observed=supported,promotion=approved,result=result)
    out=e/'核验'/(tag+'_contrast.json')
    if out.exists():must(read(out)==answer,'recompute')
    else:m.save(out,answer)
    print('VERIFIED',tag,supported,approved,result and result['ratios'])
if __name__=='__main__':
    m=driver(*sys.argv[1:3]);op=sys.argv[3];args=sys.argv[4:]
    if op=='plan':plan(m,*args)
    elif op=='check':print('VERIFIED',check(m,*args)[2]['case_name'])
    elif op=='review':review(m,*args)
    else:raise ValueError('operation')
