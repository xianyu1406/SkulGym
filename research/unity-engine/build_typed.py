from build_queries import *

def active(build):
    instrument(build)
    src=build/'src'
    def adjust(s):
        s=replace(s,'static class QueryAudit','static partial class QueryAudit')
        s=before(s,'            if(mode=="off")return;','''            if(mode=="dual"||mode=="guarded"){OpenPolicy(folder,generation);return;}
''')
        s=after(s,'internal static void Close(){','WritePolicy();')
        s=after(s,'Of<T>(string source)where T:U {','\n            if(enabled)return Search<T>(typeof(T),source,false);')
        s=after(s,'Of(Type kind,string source){','\n            if(enabled)return Search<U>(kind,source,true);')
        return s
    rewrite(src/'QueryAudit.cs',adjust)
    shutil.copyfile(here/'support/QueryPolicy.cs.in',src/'QueryPolicy.cs')
if __name__=='__main__':make(sys.argv[1],active)
