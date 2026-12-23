"""Observer-only credentials for hit attribution. No owner is inferred from a draw."""
from build_reference import *

def attribution(build):
    reference(build)
    def trace(s):
        s=replace(s,r'r1\tr2\tr3"',r'r1\tr2\tr3\tactorClass\tactorKey\tactorId\treceiverClass"')
        s=replace(s,'double value,bool crit,bool rawResult){','double value,bool crit,bool rawResult,Character source=null){')
        s=before(s,'            file.WriteLine();',r'''            file.Write('\t');file.Write(source==null?"":source.type.ToString());
            file.Write('\t');file.Write(source==null?"":source.key.ToString());
            file.Write('\t');file.Write(source==null?0:source.GetInstanceID());
            file.Write('\t');file.Write(target==null?"":target.type.ToString());
''')
        s=replace(s,'__0.critical,false);','__0.critical,false,__0.attacker.character);')
        return replace(s,'value,d.critical,rawResult);','value,d.critical,rawResult,d.attacker.character);')
    rewrite(build/'src'/'EventWatch.cs',trace)
if __name__=='__main__':make(sys.argv[1],attribution)
