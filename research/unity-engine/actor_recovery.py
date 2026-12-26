"""Reconcile a post-exit analysis error without resubmitting the completed game."""
from actor_groups import *
from actor_group_audit import inspect_group

def first():
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    key='actor_multi27';p=e/'work'/(key+'.json');s=read(p);book=p.parent/(key+'-receipts')
    original=d/'temp/gitpack52/research/unity-engine';revision='e14c8ebb5a4edb950c09669a018e2396a9f83649'
    release=read(e/'核验/action_release27.json')
    must(release['revision']==revision and release['archive']==sha(d/'temp/gitpack52/checkout.zip'),'clean release')
    before={k:sha(original/k)for k in s['scripts']}
    must(s['scripts']==before and s['sources']==references() and sha(p)==read(book/'protocol.json')['sha']and
        {k for k,h in scripts().items()if h!=before[k]}=={'actor_group_audit.py'},'only the offline consumer changed')
    must(not s['previous']and len(s['runs'])==12 and s['topology']==layout()and
         s['design']==sha(e/'基准/design02.json') and s['margin']==EXTRA,'study profile')
    r=s['runs'][0];must(r['width']==1 and r['case']=='tree' and r['work']==6000 and
            r['initial']==read(e/'基准/design02.json')['cases']['tree'],'first case')
    must(all(not (e/'实验'/v['label']).exists()and not any(book.glob(v['label']+'.*'))for v in s['runs'][1:]),'all others unissued')
    must("KeyError: 'bones'"in(p.parent/(key+'.err')).read_text('utf8',errors='replace'),'known failed read')
    g=Guard();must(dataclasses.asdict(g)==s['budgets'][r['case']],'same resource settings')
    row=inspect_group(0,d,e,p,s,r,g,book)
    must(row['frames']==6000 and row['comparable'],'same player and actual outcomes')
    return row,dict(issued=sha(p),error=sha(p.parent/(key+'.err')),recorded=sha(book/(r['label']+'.json')),
              logs=sha(p.parent/(key+'.log')),source=revision,former=before['actor_group_audit.py'],
              corrected=scripts()['actor_group_audit.py'],adapter=sha(Path(__file__)))

def resume(new):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    p=e/'work/actor_multi27.json';original=read(p)
    observed,receipt=first()
    q=e/'核验/actor_multi27_interruption.json'
    summary=dict(observed=observed,identity=receipt,unissued=list(range(1,12)),
       reason='After successful shutdown, the first group audit read bones from the compact timing endpoint. That endpoint does not contain bones. Reopened the full final observation, checked its overlapping fields and the signed controller/trajectory evidence. No change to game, guard, workload or decision policy.')
    if not q.exists():save(q,summary)
    must(read(q)==summary,'unchanged result')
    data=read(p);data.update(issued=stamp(),scripts=scripts(),
         recovery=dict(earlier=sha(p),admission=sha(q),script=sha(Path(__file__))))
    data['runs']=[dict(v,label=slug(f'{new}_{j:02d}_w{v["width"]}'))for j,v in enumerate(original['runs'][1:],1)]
    must(all(not(e/'实验'/r['label']).exists()for r in data['runs'])and time.time()<data['until'],'fresh allocation')
    certify(data,e);save(e/'work'/(slug(new)+'.json'),data)
    print('VERIFIED',observed['label'],observed['frames'],'RESUME',len(data['runs']))

def certify(q,e):
    old=read(e/'work/actor_multi27.json')
    path=e/'核验/actor_multi27_interruption.json'
    must(q['recovery']==dict(earlier=sha(e/'work/actor_multi27.json'),admission=sha(path),script=sha(Path(__file__))),
         'recovery version')
    must(all(q[k]==v for k,v in old.items()if k not in ('scripts','issued','runs')),'allocation metadata')
    strip=lambda runs:[{k:v for k,v in r.items()if k!='label'}for r in runs]
    must(strip(q['runs'])==strip(old['runs'][1:]) and q['scripts']==scripts(),'remaining jobs')
    row,identity0=first()
    source=read(path);must(source['observed']==row and source['identity']==identity0,'prior receipt')
    return row
if __name__=='__main__':resume(sys.argv[1])
