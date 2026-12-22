"""Compare identical files in two validated lab copies against shared immutable resources.
The secondary content must belong to a second independent reconstruction in the lab.
Never hard-link a user installation, mutable configuration or save to a work directory.
"""
from engine_run import *
from prepare_lab import filecopy,make_lane

def comparison_pair(subfolder):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');native=envroot('SKUL_HOME')
    must(not any((p.info['name']or'').casefold()=='skul.exe'for p in psutil.process_iter(['name'])),'cannot prepare while active')
    m=e/'基准/installation.json';index=read(m)
    duplicate=d/'temp'/slug(subfolder)/'content'
    first=d/'content'
    other=d/'instances/2-distinct/Skul'
    must(duplicate.resolve()==duplicate and duplicate.is_dir()and first.resolve()==first and not other.exists()and other.resolve()==other,'staging boundary')
    must(not native.is_relative_to(d)and not d.is_relative_to(native),'non-native roots')
    must(shutil.disk_usage(d).free>10*2**30 and shutil.disk_usage(os.environ['SystemDrive']+os.sep).free>12*2**30,'disk headroom')
    for k,r in index['files'].items():
        a=first/k;b=duplicate/k;c=native/k
        must(all(f.resolve()==f and f.is_file() for f in (a,b,c))and a.is_relative_to(first)and b.is_relative_to(duplicate),'lab file')
        must(not(a.samefile(b)or a.samefile(c)or b.samefile(c))and sha(a)==sha(b)==r['sha'],'must be distinct and verified '+k)
    if not(d/'instances/2').exists():make_lane(d,e,2)
    table={};total=0
    shared=read(d/'instances/2/prepared.json')
    for k,r in index['files'].items():
        dst=other/k;src=duplicate/k
        must(dst.resolve()==dst and dst.is_relative_to(other),'unlinked destination')
        want=shared['files'][k][1]
        if want:
            dst.parent.mkdir(parents=True,exist_ok=True);dst.hardlink_to(src);total+=r['n']
        else:filecopy(src,dst,r['sha'])
        table[k]=[dst.stat().st_mtime_ns,want]
        primary=d/'instances/1/Skul'/k
        secondary=d/'instances/2/Skul'/k
        must(sha(dst)==r['sha']and primary.samefile(secondary)==want and not primary.samefile(dst)and not dst.samefile(native/k),'mapping')
    # A unique control file and plugin directory for each participant.
    c='BepInEx/config/BepInEx.cfg';filecopy(first/c,other/c,index['private_config'])
    (other/'BepInEx/plugins').mkdir(exist_ok=True)
    save(other.parent/'prepared.json',dict(inst=sha(m),files=table,unique_assets=True))
    record=dict(utc=stamp(),profile=sha(m),total_bytes=total,assets=sum(v[1]for v in table.values()),count=len(table),
       shared=sha(d/'instances/2/prepared.json'),distinct=sha(other.parent/'prepared.json'),code=sha(Path(__file__)))
    save(e/'核验/sharing-setup.json',record)
    print('PASS verified isolated resource sets',len(table),'shared for default',record['assets'],total)
if __name__=='__main__':comparison_pair(sys.argv[1])
