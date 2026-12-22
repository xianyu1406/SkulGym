"""Join before-state observations and native hit callbacks using IDs within each launch.

Between launches, compare the sorted physical target signature (relative position,
velocity, hitbox, health and kind) with the engine's delivery *order*. This is
diagnostic only. Never sort active collision results or write controller state.
"""
from contact_review import *
from collections import defaultdict
import gzip
def before_frame(row,ident):
    ids=row['enemyIds']
    if ident not in ids:return None
    i=ids.index(ident)
    body=row['enemies'][13*i:13*i+13]
    return [row['enemyNames'][i],*body[:10],*row['enemyBoxes'][i*4:i*4+4]]

def audit(a):
    history=events(a)
    groups=defaultdict(list)
    for hit in history:groups[int(hit['tick'])].append(hit)
    rounds={};read=0
    with gzip.open(a.witness,'rb')as f:
        for t,line in enumerate(f):
            s=json.loads(line);read+=1;must(s['frame']==t,'json frame')
            tick=groups.get(t,[])
            prior=[r for r in tick if r['phase']=='contact']
            applied=[r for r in tick if r['phase']=='after']
            if len(set(h['receiver']for h in prior))<2:continue
            rolls=[float(h['value'])for h in tick if h['phase']=='draw_end']
            draws=[h for h in tick if h['phase']=='draw_begin']
            pre=[before_frame(s,int(h['receiver']))for h in prior]
            valid=not any(q is None for q in pre)and len(set(h['receiver']for h in prior))==len(prior)
            ordered=[h['receiver']for h in prior]==[h['receiver']for h in applied]
            numbers=[float(h['value']) for h in applied]
            visible=[before_frame(s,i)for i in s['enemyIds']]
            state=[s[k]for k in ('x','y','vx','vy','hp','damage','taken','kills')]
            ordered_events=[x['phase']for x in tick]==['draw_begin','draw_end','contact','after']*len(prior)
            if valid:valid=len(set(tuple(r)for r in pre))==len(pre)
            rounds[t]=dict(n=len(pre),valid=valid,paired=ordered,roll_link=ordered_events,rolls=rolls,applied=numbers,
                actual_order=pre,members=sorted(pre)if valid else None,player=state,all_targets=sorted(visible),
                critical=[q['critical']for q in prior],raw_result=[q['rawResult']for q in applied],
                before_rng=[int(a('random'+k)[t])for k in 'ABCD'],
                draw_rng=[[int(h['r'+str(k)])for k in range(4)]for h in draws],
                damage_end=float(a('damage')[t]),physical_steps=int(a('fixedNext')[t]-a('fixed')[t]))
    must(read==a.num,'missing before-state')
    return rounds
def contrast(x,y):
    same=lambda k:x[k]==y[k]
    same_inputs=all(same(k) for k in ('player','all_targets','members','before_rng','physical_steps'))
    audit_scope=all(t['valid']and t['paired']and t['roll_link']for t in (x,y))
    def head(u,v):
        for i,values in enumerate(zip(u,v)):
            if values[0]!=values[1]:return i
        return min(len(u),len(v))
    return dict(valid=audit_scope,matched=bool(audit_scope and same_inputs),changed=not same('actual_order'),same_physical_targets=same('members')and x['valid']and y['valid'],
          same_rng=same('before_rng'),same_hero=same('player'),same_visible_foes=same('all_targets'),same_roll=same('rolls'),
          shared_draw_prefix=head(x['rolls'],y['rolls']),shared_rng_prefix=head(x['draw_rng'],y['draw_rng']),
          shared_delivery_prefix=head(x['actual_order'],y['actual_order']),same_total=same('damage_end'),
          same_effect_mapping=(sorted(zip(x['actual_order'],x['applied']))==sorted(zip(y['actual_order'],y['applied'])))if audit_scope else None)

def panel(key,label):
    root=envroot('SKUL_EVIDENCE');tests=read(root/'work'/(slug(key)+'.json'))['jobs']
    art=root/'核验'/slug(label);art.mkdir()
    by={};raw={};summary0=Counter();strata=defaultdict(Counter)
    for job in tests:
        p=root/'实验'/job[0]/'slot01';t=Trace(p)
        params=t.spec['options'];must(params['mode']=='full'and t.layout['random'],'fixed trace and RNG')
        tapetest(t,root/'实验'/job[job.index('--tape')+1][6:]);must(proof(p)['complete'],'frame-end')
        by[job[0]]=audit(t);raw[job[0]]=dict(case=params['case'],workers=t.layout['workers'],frames=t.num,clock=params['extra'].get('LAB_CLOCK','wall'))
    samples=[]
    for l,r in itertools.combinations(by,2):
        if raw[l]['case']!=raw[r]['case']:continue
        first=None
        for k in sorted(by[l].keys()&by[r].keys()):
            q=contrast(by[l][k],by[r][k]);samples.append(dict(tick=k,left=l,right=r,**q))
            if q['matched']:
                summary0['matched']+=1
                if first is None:first=k
                if q['changed']:
                    summary0['changed']+=1
                    if not q['same_effect_mapping']:summary0['changed_allocation']+=1
                    if not q['same_total']:summary0['changed_total']+=1
                if first==k:
                    types=tuple(sorted([str(raw[n]['workers'])for n in [l,r]]))
                    group=strata['-'.join(types)]
                    group['matched']+=1;group['changed']+=int(q['changed'])
                    group['changed_total']+=int(not q['same_total'])
    save(art/'rounds.json',dict(settings=raw,observations={k:{str(i):v for i,v in a.items()}for k,a in by.items()}))
    save(art/'comparisons.json',dict(estimate=summary0,strata=strata,all_comparisons=samples,code=sha(Path(__file__)),source=sha(root/'work'/(key+'.json'))))
    print('PASS contact joins',len(by),'matched targets across pairs',dict(summary0),'paired starts',dict(strata))
if __name__=='__main__':panel(*sys.argv[1:3])
