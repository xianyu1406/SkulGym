"""Overlay an observed, single-tick asynchronous demand signal on the cadence study."""
from build_cadence import *
from engine_run import envroot,read,sha,save,here,slug,must
from build_probe import after
import json
def make_poll(build,record):
    observed_only(build)
    src=build/'src'
    statements=record['selected']
    must(0<len(statements)<=62 and len({row['owner']for row in statements})==len(statements)and
         all(v['method']=='MoveNext'and v['count']==1 for v in statements),'site shape')
    lines=['            Register(h,assembly,'+json.dumps(v['owner'])+','+str(i)+');'for i,v in enumerate(statements)]
    code=(here/'support/PendingObservation.cs.in').read_text(encoding='utf8')
    (src/'PendingObservation.cs').write_text(code.replace('__COUNT__',str(len(lines))).replace('__SITES__','\n'.join(lines)),encoding='utf8',newline='\n')
    def agent(s):
        # Some iterators also read a selected clock. Register the idempotent poll
        # observer first so rebuilding a patch cannot double-count clock calls.
        return before(s,'SimulationClock.Install(patches);','PendingObservation.Install(patches);')
    rewrite(src/'AgentLink.cs',agent)
    def pacing(s):
        s=replace(s,'if(mode=="off")return;', 'if(mode=="off")throw new InvalidOperationException("load observation required");')
        s=after(s,'previousState=-1;previous=0;steps=0;','PendingObservation.Open(root,generation);')
        s=before(s,'            long now=Stopwatch.GetTimestamp();','''            long claims=PendingObservation.Move(tick);
            bool natural=hold;
            hold=hold||PendingObservation.Apply(claims);
            long paid=0;
''')
        s=replace(s,'totalWait+=now-from;','paid=now-from;totalWait+=paid;')
        s=after(s,'            previous=now;','\n            PendingObservation.Recovery(tick,claims,natural,paid);')
        return after(s,'Flush(steps);stream.Dispose();stream=null;','PendingObservation.Close();')
    rewrite(src/'TransitionPace.cs',pacing)
    def observer(s):
        s=replace(s,'clearCalls dialogueCloses";','clearCalls dialogueCloses canInteract blockedPrompt dialoguePrompt hasMap equippedCount skullKey secondKey";')
        s=after(s,'static readonly double[] row=new double[columns.Split(\' \').Length];', '''
        static readonly System.Collections.Generic.Dictionary<string,int> keyIds=new System.Collections.Generic.Dictionary<string,int>();
        static int KeyId(string value){
            if(String.IsNullOrEmpty(value))return 0;
            int number;if(keyIds.TryGetValue(value,out number))return number;
            number=keyIds.Count+1;keyIds.Add(value,number);
            return number;
        }
        static void FinishKeys(){
            if(keyIds.Count==0||stream<0)return;
            using(var f=new StreamWriter(File.Open(Path.Combine(root,"observed-"+stream.ToString("D3")+".tsv"),FileMode.CreateNew))){
                foreach(var kv in keyIds)f.WriteLine(kv.Value+"\\t"+kv.Key);
            }
            keyIds.Clear();
        }''')
        s=after(s,'row[71]=s.projectileCount;', '''
            row[92]=s.interacting!=0?1:0;
            row[93]=s.blocked?1:0;row[94]=s.dialogue?1:0;
            row[95]=String.IsNullOrEmpty(s.map)?0:1;
            row[96]=s.items==null?0:s.items.Length;
            row[97]=KeyId(s.skull);row[98]=KeyId(s.nextSkull);
            ''')
        return after(s,'internal static void Release(){','FinishKeys();')
    rewrite(src/'BenchCore.cs',observer)
def generate(tag,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    q=e/'核验'/(slug(inventory)+'.json');v=read(q)
    must(v['scanner']==sha(here/'scan_waits.py') and v['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'game version')
    target=make(tag,lambda b:make_poll(b,v))
    save(target/'calls.json',dict(source=sha(q),generation=sha(here/'build_wait_probe.py'),sequence=v['selected'],
        library=sha(target/'bin/SkulGym.dll'),base=sha(here/'support/PendingObservation.cs.in')))
if __name__=='__main__':generate(*sys.argv[1:3])
