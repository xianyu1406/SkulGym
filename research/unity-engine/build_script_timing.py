"""Derive a read-only timing population from local census measurements."""
from build_engine_only import *
from build_probe import after,before
def assemble(tag,source):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(source)+'.json');q=read(p)
    must(q['code']==sha(here/'census_review.py'),'census')
    members=sorted({(v['assembly'],v['owner'],v['kind'])for d in q['cases'].values()for v in d['active']
                  if v['assembly']in ('Assembly-CSharp','spine-unity','BehaviorDesigner.Runtime','Unity.RenderPipelines.Universal.Runtime')
                  and v['kind']in ('Update','FixedUpdate','LateUpdate','OnGUI')and v['bytes']>0})
    must(10<=len(members)<=100,'bounded')
    template=here/'support/ScriptTimings.cs.in'
    def overlay(folder):
        src=folder/'src'
        script=replace(template.read_text(encoding='utf8'),'__REGISTER__','\n'.join('            Register(h,'+','.join(json.dumps(v,ensure_ascii=True)for v in row)+');' for row in members))
        (src/'ScriptTimings.cs').write_text(script,encoding='utf8',newline='\n')
        rewrite(src/'AgentLink.cs',lambda s:after(s,'InputCheck.Install(patches);','ScriptTimings.Install(patches);'))
        def tick(s):
            s=before(s,'LoopProbe.End();','ScriptTimings.Stop();')
            s=after(s,'LoopProbe.Start(root,stream);','ScriptTimings.Arm(root,stream);')
            return after(s,'if(tick==0)LoopProbe.Arm();','ScriptTimings.BeginTick();')
        rewrite(src/'BenchCore.cs',tick)
    root=build(tag,overlay,('ClockEpoch.cs','ScriptTimings.cs','BenchCore.cs','AgentLink.cs'),
       dict(source=sha(template),script=sha(Path(__file__)),survey=sha(p)))
    save(root/'counters.json',dict(targets=members,program=sha(root/'bin/SkulGym.dll'),source=sha(p)))
    print('PRESERVED',len(members),'callback bodies')
if __name__=='__main__':assemble(*sys.argv[1:3])
