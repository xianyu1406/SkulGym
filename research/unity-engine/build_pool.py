"""Pool-aware alternative fitted to lifecycle semantics, never to a map identifier."""
from build_clock import *
def pooled(build):
    clocks(build)
    p=build/'src/SceneIndex.cs'
    def update(s):
        s=replace(s,'Clear();seen.UnionWith(oracle);','Clear();seen.UnionWith(U.FindObjectsOfType<T>(true));seen.UnionWith(oracle);')
        s=replace(s,'else if(obj.gameObject.activeInHierarchy)live.Add(obj);','else if(obj.gameObject.activeInHierarchy)live.Add(obj);')
        s=replace(s,'static StreamWriter proof;','static StreamWriter proof; static StreamWriter missing;')
        s=after(s,'if(!on)return;','\n            if(shadow)missing=new StreamWriter(File.Open(Path.Combine(folder,"index-missing-"+index.ToString("D3")+".tsv"),FileMode.CreateNew));')
        s=before(s,'        internal static void Close(){','''        internal static void Miss(int t,int room,string kind,Component q){
            if(missing!=null)missing.WriteLine(t+"\\t"+room+"\\t"+kind+"\\t"+q.GetType().Name+"\\t"+q.GetInstanceID()+"\\t"+q.gameObject.activeInHierarchy+"\\t"+q.gameObject.scene.handle);
        }
''')
        s=after(s,'        internal static void Close(){','if(missing!=null){missing.Dispose();missing=null;}')
        s=replace(s,'if(!live.Contains(oracle[i]))miss++;','if(!live.Contains(oracle[i])){miss++;SceneIndex.Miss(tick,room,label,oracle[i]);}')
        return s
    rewrite(p,update)
if __name__=='__main__':make(sys.argv[1],pooled)
