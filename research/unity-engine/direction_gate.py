"""Confirm the native condition before both direction readers. Do not set user options."""
from engine_run import *
from build_probe import before,after,replace,make
from build_cadence import rewrite
from build_direction import make_source
from direction_trial import methods,launch,review
from collections import Counter
import copy

def added(s):
    s=before(s,'        static int[] counts;',r'''        static readonly int[] gateEvents=new int[2*38432];
        static int gateSites,missed;
        static void Gate(bool openedByGame){
            if(!active)return;
            int j=Time.frameCount-first;
            if(j<0||j>=38432){missed++;return;}
            gateEvents[2*j]++;
            if(openedByGame)gateEvents[2*j+1]++;
        }
''')
    s=replace(s,'if(leftSites!=1||rightSites!=1)','if(leftSites!=1||rightSites!=1||gateSites!=1)')
    s=after(s,'                yield return ins;',r'''
                var observedGate=ins.operand as MethodInfo;
                if(observedGate!=null && observedGate.Name=="get_arrowDashEnabled" &&
                    observedGate.DeclaringType.FullName=="Data.GameData+Settings"){
                    if(!observedGate.IsStatic||observedGate.ReturnType!=typeof(bool)||observedGate.GetParameters().Length!=0||
                      ins.opcode!=OpCodes.Call)throw new InvalidDataException("input option signature");
                    gateSites++;
                    yield return new CodeInstruction(OpCodes.Dup);
                    yield return new CodeInstruction(OpCodes.Call,AccessTools.Method(typeof(DirectionObserver),"Gate"));
                }''')
    return before(s,'            counts=null;',r'''            using(var g=new StreamWriter(File.Open(Path.Combine(Path.GetDirectoryName(output),"direction-gate.tsv"),FileMode.CreateNew))){
                g.WriteLine("sites\tmissed\tfirst");
                g.WriteLine(gateSites+"\t"+missed+"\t"+first);
                g.WriteLine("tick\tcalls\tpositive");
                for(int j=0;j<gateEvents.Length;j+=2)if(gateEvents[j]>0)
                    g.WriteLine((j/2)+"\t"+gateEvents[j]+"\t"+gateEvents[j+1]);
            }
''')
def build(tag,prior,inventory):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    m=d/'builds'/slug(prior);orig=read(m/'manifest.json');f=e/'核验'/(slug(inventory)+'.json')
    must(read(m/'scope.json')['script']==sha(here/'build_direction.py') and read(f)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'prior observer')
    def overlay(folder):
        make_source(folder,read(f))
        rewrite(folder/'src/DirectionObserver.cs',added)
    b=make(tag,overlay);q=read(b/'manifest.json');src=q['sources'];base=orig['sources']
    must(sorted(src)==sorted(base)and [k for k in base if base[k]!=src[k]]==['DirectionObserver.cs'],'extra observation only')
    save(b/'scope.json',dict(generator=sha(Path(__file__)),changed='DirectionObserver.cs',program=q['dll'],base=orig['dll'],
         observed=src['DirectionObserver.cs'],original=base['DirectionObserver.cs'],proof=sha(m/'scope.json')))
def plan(tag,prior,previous_results,program,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');f=e/'work'/(slug(prior)+'.json');s=read(f)
    m=e/'核验'/(slug(previous_results)+'.json');v=read(m);b=d/'builds'/slug(program)
    q=read(b/'scope.json')
    must(q['generator']==sha(Path(__file__))and q['base']==next(iter(s['versions'].values()))and
        v['plan']==sha(f)and methods()==s['audit']and time.time()<until<=time.time()+86400,'frozen observer')
    new=copy.deepcopy(s);jobs=[];roles={};seals={}
    for i,j in enumerate([0,1,4,5]):
        old=s['jobs'][j];name=slug(f'{tag}_{i:02d}');row=[name,*old[1:]]
        row[row.index('--build')+1]=program
        if j>1:row[row.index('--frames')+1]='12000'
        else:seals[name]=s['input_sha'][old[0]]
        jobs.append(row);roles[name]=s['roles'][old[0]]
    new.update(issued=stamp(),until=until,roles=roles,jobs=jobs,input_sha=seals,origin=sha(f),first=sha(m),
               gate_observer=sha(Path(__file__)),instrument=sha(b/'scope.json'),versions={program:q['program']},
               aim='Record the output of the preceding settings getter in the existing action path. Preserve the result for the native branch. Two short replays and two autonomous starts. No settings changes.')
    save(e/'work'/(slug(tag)+'.json'),new)
    print('DIRECTION GATE',roles)
def decode(lines,n,unity,target):
    must(lines[0].split()==['sites','missed','first']and lines[2].split()==['tick','calls','positive'],'layout')
    a,b,c=map(int,lines[1].split())
    must(a==1 and b==0 and c==unity,'trace coverage')
    prev=-1;totals=Counter();focus={}
    for row in lines[3:]:
        i,calls,positive=map(int,row.split())
        must(i>prev and 0<=positive<=calls and calls>0,'key window')
        prev=i
        if i>=n:
            totals.update(outside=calls);continue
        totals.update(frames=1,calls=calls,positive=positive,mixed=int(0<positive<calls))
        if target is not None and i in [target,target+1]:focus[str(i)]=[calls,positive]
    return dict(counts=totals,focus=focus)
def checked(name,previous,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');s=read(f);q=e/'核验'/(slug(previous)+'.json');old=read(q)
    must(s['gate_observer']==sha(Path(__file__))and old['plan']==sha(f)and len(old['records'])==4,'gate study')
    rows=[];all0=Counter()
    from time_review import Trace
    for v in old['records']:
        h=e/'实验'/v['tag']/'slot01';g=h/'direction-gate.tsv';l=Trace(h)
        must(sha(h/'meter-000.f64')==v['meter']and l.num==v['inputs'],'measurement')
        r=decode(g.read_text(encoding='utf-8-sig').splitlines(),l.num,int(l('unity')[0]),s['event']['second']if v['target']else None)
        r.update(tag=v['tag'],role=v['role'],case=v['case'],frames=l.num,reads=v['marks'],target=v['target'],source=sha(g))
        rows.append(r);all0.update(r['counts'])
        all0.update(controls=l.num,markers=v['marks']['flagged'],action_reads=v['marks'].get('calls',0))
        print(r['tag'],dict(r['counts']),r['focus'],v['marks']['flagged'],v['marks'].get('calls',0))
    save(e/'核验'/(slug(out)+'.json'),dict(earlier=s['first'],outcomes=sha(q),plan=sha(f),method=sha(Path(__file__)),
        observations=rows,totals=all0,scope='Additional reads during active processing only. A false arrow-dash setting precedes, but does not change, the native direction getter branches. Nothing about the user profile is inferred.'))
    print('GATE',all0)
if __name__=='__main__':
    if sys.argv[1]=='build':build(*sys.argv[2:5])
    elif sys.argv[1]=='launch':
        label=slug(sys.argv[2])
        must(read(envroot('SKUL_EVIDENCE')/'work'/(label+'.json'))['gate_observer']==sha(Path(__file__)),'same program')
        launch(label)
    else:
        label,partial,out=sys.argv[1:4]
        review(label,partial);checked(label,partial,out)
