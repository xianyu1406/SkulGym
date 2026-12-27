"""Generate a fresh mechanical copy. Keep the engine, observations and original global safeguards."""
from overlap_launch import connect,ROOT
from launch_impact import read,sha,must
import sys,shutil

def replace(src,a,b):
    must(src.count(a)==1,'base statement '+a[:58])
    return src.replace(a,b)
def v2(content):
    code=replace(content,'from real_capacity import *','from real_capacity import *\nfrom phase_guard import validate_profile,MeasuredPool,Arrival')
    code=replace(code,"required=('engine_grid.py',","required=('phase_guard.py','phase_forecast.py','phase_matrix.py','group-control.json','engine_grid.py',")
    # This copy only runs the registered phase-forecast workload.
    code=code[:code.index('def budget_for(s,r):')]+'''def budget_for(s,r):
    return validate_profile(s,r)[0]
'''+code[code.index('def register(tag,units,until,description,previous=(),envelopes=()):'):]
    code=replace(code,"extra=512 if r['case']in ('tree','hero')else 1408","extra=validate_profile(s,r)[1]")
    code=replace(code,"v['supplement']==(512 if r['case']in ('hero','tree')else 1408)","v['supplement']==validate_profile(s,r)[1]")
    code=replace(code,"h=Pool(r['label'],n,g)","h=MeasuredPool(r['label'],n,g)\n    _,supplement,h.title_limit=validate_profile(s,r)\n    must(supplement==v['supplement'],'envelope')")
    code=replace(code,'o,Placement(h,k,r,s,join)','o,Arrival(h,k,r,s,join)')
    code=replace(code,"        previous.append(len(a['peers']))","""        ready=read(path/'ready.json')
        must(ready['isolated']and ready['at_ready']['private']<=validate_profile(s,r)[2],'title')
        previous.append(len(a['peers']))""")
    return code
def prepare(root,identifier,name):
    m=connect(root,identifier)
    d=m.envroot('SKUL_LAB');dest=d/'temp'/m.slug(name)
    before=read(m.here/'generation.json');names=set(before['source']);files={}
    extra=('phase_guard.py','phase_forecast.py','phase_matrix.py','launch_impact.py')
    must(not dest.exists()and dest.resolve()==dest and dest.parent==m.here.parent and not names.intersection(extra),'new')
    code=v2((m.here/'engine_bench.py').read_text('utf-8-sig'));compile(code,'admission','exec')
    dest.mkdir()
    for n in sorted(names|set(extra)):
        current=m.here/n if n in names else ROOT/n
        new=dest/n
        if n=='engine_bench.py':new.write_text(code,encoding='utf8',newline='\n')
        else:shutil.copyfile(current,new)
        files[n]=[sha(current),sha(new)]
    must([k for k,a in files.items()if a[0]!=a[1]]==['engine_bench.py'],'only controller gates')
    m.save(dest/'group-control.json',dict(base=identifier,stage=sha(ROOT/'stage_guarded_loading.py'),files=files,
        added=list(extra),changes=['title proof','mandatory calibration','retire earlier','supplement per in-flight client']))
    print('PREPARED',len(files),sha(dest/'group-control.json'))
if __name__=='__main__':prepare(*sys.argv[1:4])
