"""Opt-in active pool index with sampled native sentinels and session-wide fallback.

The default remains the original query. Sampling can discover violations, but
cannot certify undetected calls. Run a 100% same-frame audit on new workloads.
"""
from build_callback import *
def guard(build):
    callbacks(build)
    attach_guard(build)
def attach_guard(build):
    src=build/'src'
    def change(s):
        s=after(s,'static readonly bool on=mode!="off";','''
        internal static readonly bool guarded=mode=="guarded";
        internal static bool fallback;
        internal static int checkCount,uses,faults,nativeAfter;
        static string verdict;
''')
        s=replace(s,'return shadow||Array.IndexOf(mode.Split(\',\'),kind)>=0;','return shadow||guarded||Array.IndexOf(mode.Split(\',\'),kind)>=0;')
        s=after(s,'            if(!on)return;','''
            fallback=false;checkCount=uses=faults=nativeAfter=0;
            verdict=Path.Combine(folder,"sentinel-"+index.ToString("D3")+".tsv");''')
        s=after(s,'        internal static void Close(){','''
            if(verdict!=null){
                using(var f=new StreamWriter(File.Open(verdict,FileMode.CreateNew))){
                    f.WriteLine("mode\\tsampled\\tused\\tfaults\\tnativeAfter");
                    f.WriteLine(mode+"\\t"+checkCount+"\\t"+uses+"\\t"+faults+"\\t"+nativeAfter);
                }
                verdict=null;
            }
            ''')
        s=before(s,'        readonly string label;','        int callsSinceCheck;\n')
        s=replace(s,'if(!enabled){target.Clear();','if(!enabled||SceneIndex.fallback){if(SceneIndex.fallback)SceneIndex.nativeAfter++;target.Clear();')
        s=replace(s,'bool check=SceneIndex.shadow||all;','''if(tick==0)callsSinceCheck=0;
            bool sentinel=SceneIndex.guarded&&!all&&++callsSinceCheck>=16;
            if(sentinel)callsSinceCheck=0;
            bool check=SceneIndex.shadow||all||sentinel;''')
        s=before(s,'            SceneIndex.Log(tick,room,label,check?oracle.Length:-1,','''            if(check){
                SceneIndex.checkCount++;
                if(diff!=0||miss!=0||extra!=0){
                    SceneIndex.faults++;
                    if(SceneIndex.guarded)SceneIndex.fallback=true;
                }
            }else SceneIndex.uses++;
''')
        return s
    rewrite(src/'SceneIndex.cs',change)
if __name__=='__main__':make(sys.argv[1],guard)
