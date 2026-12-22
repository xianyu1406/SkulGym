"""Instrument only controller-side object queries, no game assembly edits."""
from build_callback import *
import re
def instrument(build):
    callbacks(build)
    src=build/'src'
    blocks=0
    for file in sorted(src.glob('*.cs')):
        piece=file.read_text(encoding='utf-8-sig')
        def swap(m):
            part,name=m.groups()
            if name=='true':return m[0]
            return 'QueryAudit.Of'+(part or '')+'('+(name+',' if name else '')+'"'+file.stem+'")'
        changed=re.sub(r'(?:U|UnityEngine\.Object)\.FindObjectsOfType(<[^>()]+>)?\(([^()]*)\)',swap,piece)
        if changed!=piece:
            file.write_text(changed,encoding='utf8',newline='\n')
            blocks+=changed.count('QueryAudit.Of')
    must(blocks==22,'query sites '+str(blocks))
    shutil.copyfile(here/'support/QueryAudit.cs.in',src/'QueryAudit.cs')
    def link(s):
        s=after(s,'CallbackWatch.Close();','QueryAudit.Close();')
        s=after(s,'CallbackWatch.Prepare(root,stream);','QueryAudit.Prepare(root,stream);')
        return after(s,'LabClock.Frame(tick);','QueryAudit.Start(tick,room);')
    rewrite(src/'BenchCore.cs',link)
if __name__=='__main__':make(sys.argv[1],instrument)
