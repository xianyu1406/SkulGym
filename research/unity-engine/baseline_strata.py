"""Distinguish equal requested seeds from equal first observed Unity RNG state.
Do not filter the declared estimand; add a separately labelled sensitivity result.
"""
from block_review import interval
from time_review import *

def strata(key,tag):
    base=envroot('SKUL_EVIDENCE');p=base/'核验'/slug(key)
    series=read(base/'work'/(key+'.json'))
    meta=read(p/'paired.json');panels=meta.get('blocks',meta.get('paired',[]));rows=[]
    must(len(panels)*4==len(series['jobs']),'matched design')
    for n,case in enumerate(panels):
        batch=series['jobs'][n*4:n*4+4]
        signals=[];controllers=set();entry_scene=set();clock=[];seeds=set();first_inputs=[]
        for job in batch:
            d=base/'实验'/slug(job[0]);t=Trace(d/'slot01')
            must(t.end['case']==case['case']and t.layout['random'],'setup')
            controls=job[job.index('--tape')+1];must(controls.startswith('@runs/'),'evidence')
            tapetest(t,base/'实验'/controls[6:])
            signals.append(tuple(int(t('random'+k)[0])for k in 'ABCD'))
            seeds.add(int(t('seed')[0]));controllers.add(read(d/'slot01/admission.json')['dll'])
            a=read(t.folder/'entry.json')
            entry_scene.add((a['chapter'],a['map'],a['skull'],a['gold'],a['hp'],a['room'],a['difficulty'],tuple(a['traits']),tuple(a['tech'])))
            clock.append(t('unscaled')[0]);first_inputs.append(int(t('mask')[0]))
        must(len(controllers)==1 and len(first_inputs)==4 and len(set(first_inputs))==1 and len(seeds)==1,'uncontrolled starting versions')
        n_rng=len(set(signals));n_scene=len(entry_scene)
        facts=dict(case=case['case'],starting_rng_states=n_rng,known_starting_worlds=n_scene,uniform_rng=n_rng==1,uniform_visible=n_scene==1,
                duration_first_unscaled_range=[float(min(clock)),float(max(clock))],ratio=case.get('ratio',case.get('ratios')))
        rows.append(facts)
    groups={}
    for name,group in [('all',rows),('same_initial_signal',[r for r in rows if r['uniform_rng']and r['uniform_visible']]),
                       ('mixed_at_start',[r for r in rows if not(r['uniform_rng']and r['uniform_visible'])])]:
        if not group:continue
        shared=set.intersection(*(set(x['ratio'])for x in group))
        groups[name]=dict(n=len(group),cases=[x['case']for x in group],
             estimates={k:interval([r['ratio'][k]for r in group])for k in sorted(shared)})
        print(name,len(group),groups[name]['estimates']['active'])
    save(base/'核验'/(slug(tag)+'.json'),dict(protocol=sha(base/'work'/(key+'.json')),data=sha(p/'paired.json'),code=sha(Path(__file__)),
        definition='Pre-input signal sensitivity, exploratory only. Does not replace all enrolled starts, establish hidden state equivalence or remove early stops.',blocks=rows,groups=groups))
if __name__=='__main__':strata(sys.argv[1],sys.argv[2])
