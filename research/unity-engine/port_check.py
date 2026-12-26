"""Live verification by external replay and a deliberate caller boundary."""
from native_port import *
from engine_only_review import projection

def exercise(name,case,wire,size,early):
    e=envroot('SKUL_EVIDENCE')
    must(case in ('tree','hero')and wire in ('text','bin','dual')and size in ('mixed','single','normal'),'scope')
    source=e/'实验'/('tree01'if case=='tree'else'longidx_hero01')/'slot01/actions.bin'
    ref=e/'实验'/('raw_worker26_05_tree'if case=='tree'else'raw_worker26_00_hero')/'slot01'
    limit=6000 if case=='tree'else 12000
    n=1621 if early else limit
    keys=struct.unpack('<%di'%n,source.read_bytes()[:4*n])
    plan={'mixed':[1,8,60,31,3,420,960,64,3,1],'normal':[240],'single':[1]}[size]
    save(e/'work'/(slug(name)+'.api.json'),dict(case=case,packets=plan,short=early,limit=limit,exposure=n,source=sha(source),
        code=sha(Path(__file__)),driver=sha(here/'native_port.py'),wire=wire,at=stamp()))
    state=None
    print('START',0,name,stamp(),flush=True)
    with NativePort(case,limit,wire=wire,label=name)as active:
        state=active.reset_state
        assert state['frame']==0 and len(state)==368
        for width in itertools.cycle(plan):
            i=active.frame;stop=min(n,i+width)
            if i==stop:break
            batch=keys[i:stop]
            state=active.step(batch[0]if len(batch)==1 else batch)
            must(state['frame']==stop and len(state)==368 and active.frame==stop,'response')
            if active.done:break
        must(active.frame==n and active.done!=early,'end')
    v=verify_run(name);must(v==read(e/'实验'/name/'port-check.json')and active.verified,'independent check')
    a=Trace(ref);b=Trace(active.slot);z=projection(a,b)
    must(not z['command_changes']and not z['projected_changes']and (z['equivalent']if not early else b.end['terminal']=='caller_end'),'cross-run reference')
    save(e/'核验'/(name+'_api.json'),dict(case=case,actor=sha(Path(__file__)),protocol=sha(e/'work'/(name+'.api.json')),
        attestation=sha(active.home/'port-check.json'),verification=v,baseline=sha(ref/'meter-000.f64'),compare=z,terminal=b.end['terminal']))
    print('PASS COMPLETE',name,n,b.end['terminal'],v['packets'],round(v['verified']['rate'],2))
if __name__=='__main__':exercise(sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5]=='short')
