"""Account for the title separately from a controlled playable prefix."""
from load_review import *
from contact_review import proof
from time_review import intrinsic

def one(d):
    p=d/'slot01';v=Trace(p);c=boot(p);keys=v.spec['options']['extra']
    scene=[(r['name'],r['fixed'])for r in c['milestones']if r['name'].startswith(('loaded','switch','prompt','private'))]
    ready=read(p/'ready.json')
    cb=proof(p);must(cb['complete']and cb['callbacks']==v.num,'frame end')
    x=launch_record(v)
    return dict(tag=d.name,condition=keys['LAB_BOOT'],begin=keys.get('LAB_BOOT_FIRST'),end=keys.get('LAB_BOOT_LAST'),
         checkpoints=scene,engine_before_ready=c['logical'],fixed_before_ready=c['fixed'],cpu_at_ready=ready['at_ready']['cpu'],
         rendered_updates=c['frames'],real_before_ready=c['unscaled'],startup=c['boot'],reset=v.end['reset'],
         frames=v.num,trigger=x['firsts'],endpoint=x['endpoint'],action_errors=x['checks']['proposed_diff'],trace=sha(v.slot/'meter-000.f64'))
def summary0(key,tag):
    root=envroot('SKUL_EVIDENCE');path=root/'work'/(slug(key)+'.json')
    info=read(path);tested=[];reference=None
    for job in info['jobs']:
        p=root/'实验'/slug(job[0])
        t=Trace(p/'slot01');r=one(p)
        if reference is None:
            must(r['condition']=='passive','order');reference=t
        q=intrinsic(reference,t)
        r.update(first_divergence=q['first'],endpoint_changed=[k for k,v in q['end'].items()if not v],coverage=q['coverage'])
        tested.append(r)
        print(job[0],round(r['startup'],3),r['fixed_before_ready'],round(r['engine_before_ready'],4),
              round(r['cpu_at_ready'],3),r['first_divergence'],r['action_errors'],len(r['endpoint_changed']))
    out=root/'核验'/slug(tag);out.mkdir()
    save(out/'menu.json',dict(source=sha(path),reviewer=sha(Path(__file__)),entries=tested))
    print('PASS boot markers',len(tested))
if __name__=='__main__':summary0(sys.argv[1],sys.argv[2])
