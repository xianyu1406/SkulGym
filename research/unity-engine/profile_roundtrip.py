"""Prepare the frozen file-guard experiment without altering the earlier same-name supervisor profiler."""
from engine_run import *

def prepare(name):
    d=envroot('SKUL_LAB');root=d/'temp'/slug(name)
    must(root==root.resolve()and root.parent==d/'temp'and not root.exists(),'new folder')
    root.mkdir();sources={}
    for p in [*sorted(here.glob('*.py')),here/'research-profile.json',here/'state_schema.json']:
        if p.name.startswith('test_')and p.name!='test_profile_io.py':continue
        called=here/'observer_variant/guard_cost.py'if p.name=='guard_cost.py'else p
        dest=root/p.name
        shutil.copyfile(called,dest)
        must(sha(dest)==sha(called),'copy')
        sources[p.name]=dict(path=called.relative_to(here).as_posix(),checksum=sha(called))
    (root/'support').mkdir()
    for filename in ['support/FrameQueue.cs.in']:
        src=here/filename;dst=root/filename;shutil.copyfile(src,dst)
        must(sha(src)==sha(dst),'source')
        sources[filename]=dict(path=filename,checksum=sha(dst))
    save(root/'file-study.json',dict(generation=sha(Path(__file__)),sources=sources))
    print('STAGED',root.name,len(sources),sources['guard_cost.py'])
    return root
if __name__=='__main__':prepare(sys.argv[1])
