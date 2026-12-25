"""One explicit amendment of a finite cold-capture plan, after a capacity refusal.
Never reuse a result directory, reissue observed controls, or replace a measured arm.
"""
from engine_run import *
from reconcile import receipt
from cadence_panel import options,launch,N,header,BUILD

def check_version(e,p):
    d=envroot('SKUL_LAB');config=e/'基准'/(slug(p['panel'])+'.panel.json')
    must(sha(config)==p['extra_design']and sha(e/'基准/design02.json')==p['design'],'entry conditions')
    for k,f in [('driver','engine_run.py'),('guard','resources.py'),('capacity','capacity.py'),
               ('planner','cadence_panel.py'),('analysis','cadence_review.py')]:
        must(p[k]==sha(here/f),'program changed '+f)
    for k,v in p['versions'].items():must(sha(d/'builds'/slug(k)/'bin/SkulGym.dll')==v,'library')
    return read(config)
def index(e,p,tag):
    rows=p['jobs'];provenance=p.get('provenance',{})
    return {q[0]:provenance.get(q[0],tag)for q in rows}

def amend(tag,label,joined,at):
    e=envroot('SKUL_EVIDENCE');work=e/'work'
    src=work/(slug(tag)+'.json');old=read(src);idx=index(e,old,tag)
    check_version(e,old)
    must(time.time()<old['until']and 0<=at<len(old['jobs']),'bounded assignment')
    for row in old['jobs'][:at]:
        r=receipt(e,idx[row[0]],row[0])
        must(r['exit']==0 and 'timing.json'in r['hashes'],'missing history')
    prior=old['jobs'][at];name=prior[0];d=e/'实验'/name
    r=receipt(e,idx[name],name)
    fail=read(d/'safety.json');budget=read(d/'preflight.json')
    must(r['exit']!=0 and fail['admissions']==0 and fail['samples']==0 and budget['denied']==['commit'],'only preflight commit refusals')
    must(fail['no_clients']and fail['original_binaries_unchanged']and fail['save_unchanged']and not fail['faults'],'safe shutdown')
    must(not any(d.glob('slot*'))and not(d/'timing.json').exists()and (d/'resources.jsonl').stat().st_size==0,'no execution')
    must(not any((e/'实验'/row[0]).exists()for row in old['jobs'][at+1:]),'future assignment already used')
    fresh=slug(name+'r')
    must(not(e/'实验'/fresh).exists(),'result directory already exists')
    remaining=[list(s)for s in old['jobs'][at:]]
    remaining[0][0]=fresh
    amendment=dict(issued=stamp(),source=tag,original=sha(src),position=at,refused=name,token=fresh,
        record=sha(d/'safety.json'),preflight=sha(d/'preflight.json'),code=sha(Path(__file__)),
        reason='No input issued. Preserve refusal costs and completed rows. Resume undispatched steps with identical settings.')
    tx={k:v for k,v in old.items()if k not in ('provenance','amendments','input_sha','roles','jobs')}
    tx.update(jobs=remaining,issued=stamp(),amendments=old.get('amendments',[])+[amendment])
    for field in ('input_sha','roles'):
        if field in old:
            tx[field]={v[0]:old[field][old['jobs'][j+at][0]]for j,v in enumerate(remaining)}
    tail=work/(slug(label)+'.json');total=work/(slug(joined)+'.json')
    must(not(tail.exists()or total.exists()),'immutable plan')
    save(tail,tx)
    complete=old['jobs'][:at]+remaining
    idx2={row[0]:idx[row[0]]if j<at else label for j,row in enumerate(complete)}
    merged=dict(tx,jobs=complete,provenance=idx2,tail=sha(tail),summary_only=True)
    for field in ('input_sha','roles'):
        if field in old:merged[field]={q[0]:old[field][p[0]]for q,p in zip(complete,old['jobs'],strict=True)}
    save(total,merged)
    print('FROZEN undispatched only',label,len(remaining),'new label',fresh,'preserved',at)
def verify_integrity(e,key,spec):
    order=index(e,spec,key)
    for arm in spec.get('amendments',[]):
        src=e/'work'/(slug(arm['source'])+'.json')
        must(sha(src)==arm['original'],'history')
        d=e/'实验'/slug(arm['refused'])
        must(sha(d/'safety.json')==arm['record']and sha(d/'preflight.json')==arm['preflight'],'missing interruption')
        before=read(src)['jobs']
        for i,(a,b)in enumerate(zip(before,spec['jobs'],strict=True)):
            must(a[1:]==b[1:]and b[0].startswith(a[0])and not b[0][len(a[0]):].strip('r'),'replacement changed options')
    for row in spec['jobs']:
        k=row[0]
        part=read(e/'work'/(slug(order[k])+'.json'))
        must(row in part['jobs'],'missing source row')
        r=receipt(e,order[k],k)
        must(r['exit']==0 and 'timing.json'in r['hashes'],'unclosed assignment '+k)
        s=read(e/'实验'/k/'safety.json')
        must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults'],'safety')
def plan_replay(source,key):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(source)+'.json');p=read(f)
    panel=check_version(e,p);verify_integrity(e,source,p)
    cfg=header(p['panel'],p['until'])
    jobs=[];lookup={};actions={};roles={}
    for j,(cmd,g)in enumerate(zip(p['jobs'],panel['groups'],strict=True)):
        case=g['case'];name=cmd[0]
        must(cmd==launch(name,p['panel'],case,'pace'),'capture protocol')
        home=e/'实验'/name
        rank=read(home/'manifest.json')
        must(rank['case']==panel['cases'][case]and rank['options']['mode']=='auto','capture identity')
        lookup[case]=name
        tape=name+'/slot01/sample-000/actions.bin'
        n=read(home/'timing.json')['frames']
        must(0<n<=N and (e/'实验'/tape).stat().st_size==4*n,'length')
        if n<N:must(read(home/'slot01/e000/result.json')['terminal']!='budget','short budget')
        for i,arm in enumerate(g['sequence']):
            tag=slug(key+'_'+str(j)+'_'+str(i));row=launch(tag,p['panel'],case,arm,'@runs/'+tape)
            row[row.index('--frames')+1]=str(n)
            jobs.append(row);actions[tag]=sha(e/'实验'/tape);roles[tag]=arm
    cfg.update(capture=sha(f),capture_name=source,sources=lookup,jobs=jobs,roles=roles,input_sha=actions,
        reference_name_map=sha(Path(__file__)),purpose=panel['rule'])
    save(e/'work'/(slug(key)+'.json'),cfg)
    print('FROZEN matched input replay',len(jobs))
if __name__=='__main__':
    if sys.argv[1]=='amend':amend(*sys.argv[2:5],int(sys.argv[5]))
    elif sys.argv[1]=='replay':plan_replay(*sys.argv[2:4])
