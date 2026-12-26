"""Screen the potential of a mipmap setting before proposing any renderer change."""
from build_engine_only import *
from build_probe import after,before
from engine_bench import donor,knobs
from engine_only_review import inspect_one,projection
from evidence import Trace
import csv,statistics

def scanner(folder):
    def mod(s):
        s=after(s,'HeapWatch.Start(root,stream);','TextureInventory.Open(root,stream);')
        s=after(s,'HeapWatch.Check(tick,room);','TextureInventory.Frame(tick,room);')
        return after(s,'HeapWatch.Stop();','TextureInventory.Close();')
    rewrite(folder/'src/BenchCore.cs',mod)
    shutil.copyfile(here/'support/TextureInventory.cs.in',folder/'src/TextureInventory.cs')

def origin():
    e=envroot('SKUL_EVIDENCE');inputs={}
    for k in ('heap_combat','heap_mirror'):
        h=e/'实验'/k;f=h/'slot01/assets-000.tsv';s=read(h/'safety.json')
        must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults'],'prior material')
        with f.open(encoding='utf-8-sig')as stream:
            rows=[z for z in csv.DictReader(stream,delimiter='\t')if z['type']=='Texture2D']
        values=[int(z['bytes'])for z in rows]
        must(len(rows)>1 and min(values)>0,'reported texture native bytes')
        inputs[k]=dict(sha=sha(f),rows=len(rows),min=min(values),max=max(values))
    return dict(inputs=inputs,code=sha(Path(__file__)),observer=sha(here/'support/TextureInventory.cs.in'))

def create(tag):
    h=build(tag,scanner,('BenchCore.cs','ClockEpoch.cs','TextureInventory.cs'),origin())
    old=read(envroot('SKUL_LAB')/'builds/pureclock26/manifest.json')['sources']
    fresh=read(h/'manifest.json')['sources']
    must([k for k in fresh if fresh[k]!=old.get(k)]==['BenchCore.cs','TextureInventory.cs'],'instrument only')
    print('CREATED',tag,sha(h/'bin/SkulGym.dll'))

def plan(key,tag,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');p=d/'builds'/tag
    meta=read(p/'engine-only.json')
    must(meta['extension']==origin()and meta['program']==sha(p/'bin/SkulGym.dll')and time.time()<until<=time.time()+86400,'study')
    flags=knobs(tag,{});flags['LAB_MIP_SCAN']='1';jobs=[]
    for i,c in enumerate(('tree','hero','combat','mirror')):
        t=donor(c)
        jobs.append([slug(f'{key}_{i:02d}'),'--case',c,'--build',tag,'--mode','engine','--threads','1',
              '--frames',str(t['frames']),'--batch','960','--extra',json.dumps(flags,separators=(',',':')),
              '--tape','@runs/'+t['name']+'/slot01/actions.bin'])
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
         capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={tag:meta['program']},origin=origin(),
         jobs=jobs,question='Separate multi-level textures from those without a pyramid. Do not change quality, unload assets or read pixels. Zero means unknown cost. The sum of reported native object bytes is not equal to private process memory.'))
    print('PLAN',len(jobs))

def extract(t):
    f=t.slot/'texture-inventory.tsv'
    with f.open(encoding='utf-8-sig')as stream:
        rows=[{k:int(v)for k,v in line.items()}for line in csv.DictReader(stream,delimiter='\t')]
    expected=[i for i in range(t.num)if i in (0,240)or i%3600==0 or t('room')[i]!=t('room')[i-1]]
    must([r['tick']for r in rows]==expected,'complete snapshots')
    for r in rows:
        must(min(r.values())>=0 and r['registered']==r['missing']+r['flat']+r['pyramid'] and
          r['frequency']>0 and r['room']==t('room')[r['tick']],'partition')
        for g in ('flat','pyramid'):
            must(r[g+'Readable']<=r[g]and r[g+'Zero']<=r[g]and (r[g+'Native']>0)==(r[g]>r[g+'Zero']),'measurement')
    return dict(raw=rows,sha=sha(f),reported_peak=max(r['flatNative']+r['pyramidNative']for r in rows),
           multi_level_peak=max(r['pyramidNative']for r in rows),multi_count_peak=max(r['pyramid']for r in rows),
           unknown_multi_peak=max(r['pyramidZero']for r in rows),unknown_flat_peak=max(r['flatZero']for r in rows),
           scan_s=sum(r['ticks']/r['frequency']for r in rows))

def review(key,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(key)+'.json');s=read(f);book=f.parent/(key+'-receipts')
    must(s['origin']==origin()and read(book/'protocol.json')['protocol']==sha(f),'binding')
    rows=[]
    for job in s['jobs']:
        k=job[0];r=book/(k+'.json');v=read(r);h=e/'实验'/k
        must(v['exit']==0 and len(v['hashes'])==4 and all(sha(h/name)==val for name,val in v['hashes'].items()),'delivery')
        c=job[job.index('--case')+1];original=donor(c);act=e/'实验'/original['name']/'slot01/actions.bin'
        m=read(h/'manifest.json')
        must(m['case']==read(e/'基准/design02.json')['cases'][c]and m['options']['extra']==json.loads(job[job.index('--extra')+1]),'settings')
        z,records=inspect_one(h,act,next(iter(s['versions'].values())),1,original['frames'])
        t=records[0]
        must(not z['alarms']and not z['page_growth']and z['callbacks']==t.num,'safety')
        scope=extract(t)
        base=('raw_worker26_05_tree'if c=='tree'else'raw_worker26_00_hero'if c=='hero'else 'layerbase01_00_engine'if c=='combat'else'layerbase01_02_engine')
        diag=projection(Trace(e/'实验'/base/'slot01'),t)
        print(k,c,t.num,len(scope['raw']),scope['multi_count_peak'],scope['unknown_multi_peak'],
              *[round(scope[j]/2**20,3)for j in ('reported_peak','multi_level_peak')],z['peak'])
        rows.append(dict(case=c,inventory=scope,receipt=sha(r),measures=z,comparison=diag))
    save(e/'核验'/(slug(out)+'.json'),dict(code=sha(Path(__file__)),plan=sha(f),samples=rows,
         scope='Snapshot counts, no exhaustive peak bound. Never equate measured native object memory with reclaimable private bytes or absent counters with zero. No default engine change.'))
if __name__=='__main__':
    if sys.argv[1]=='build':create(sys.argv[2])
    elif sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:review(*sys.argv[1:3])
