"""Opt-in shadow object-list observer. The default remains a full scan."""
from build_probe import *
def index(build):
    file=build/'src/LiveObjects.cs'
    s=file.read_text(encoding='utf8')
    s=before(s,'        static int generation=', '''        static readonly IndexList<Character> indexActors=new IndexList<Character>("actors");
        static readonly IndexList<InteractiveObject> indexProps=new IndexList<InteractiveObject>("props");
        static readonly IndexList<Projectile> indexShots=new IndexList<Projectile>("shots");
''')
    for old,new in [('flying.Add(__instance);','indexShots.Born(__instance);'),('actors.Add(__instance);','indexActors.Born(__instance);'),
                    ('actors.Remove(__instance);','indexActors.Retire(__instance);'),('props.Add(__instance);','indexProps.Born(__instance);')]:
        s=after(s,old,new)
    for name,t,cache in [('actors','Character','indexActors'),('props','InteractiveObject','indexProps'),('flying','Projectile','indexShots')]:
        s=replace(s,f'{name}.Clear();{name}.UnionWith(U.FindObjectsOfType<{t}>());',f'{cache}.Load(frame,room,all,{name});')
    file.write_text(s,encoding='utf8',newline='\n')
    p=build/'src/BenchCore.cs';s=p.read_text(encoding='utf8')
    s=after(s,'LoopProbe.End();','SceneIndex.Close();')
    s=after(s,'LoopProbe.Start(root,stream);','SceneIndex.Open(root,stream);')
    p.write_text(s,encoding='utf8',newline='\n')
if __name__=='__main__':make(sys.argv[1],index)
