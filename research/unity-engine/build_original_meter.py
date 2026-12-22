"""Rebuild the timing overlay from the first worker study."""
from build_probe import *
def original(build):
    # Additional probes are not referenced by this version. Compile exactly the
    # same 92 sources by placing the reference list in a separate clean folder.
    src=build/'src'
    holding=build/'uncompiled';holding.mkdir()
    for f in (here/'probe').glob('*.cs'):
        if f.name=='BenchCore.cs':continue
        p=src/f.name
        must(p.resolve()==p and p.is_relative_to(src)and sha(p)==sha(f),'scope')
        p.rename(holding/f.name)
    old=(here/'support/BenchCore.v1.cs.in').read_text(encoding='utf8').splitlines()
    must(len(old)==159 and not old[43].strip(),'historical source layout')
    old[43]=' '*8
    (src/'BenchCore.cs').write_bytes(('\r\n'.join(old)+'\r\n').encode())
    must(sha(src/'BenchCore.cs')=='1e6c71c2d816bfd859b80721f54b160c401d6d8a70483c8e61c25f5ccf5d5812','historical source checksum')
    must(len(list(src.glob('*.cs')))==92,'source set')
if __name__=='__main__':make(sys.argv[1],original)
