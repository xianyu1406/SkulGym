"""File-backed sharing experiment. Same private writable paths for every run.
Do not confuse content aliasing on disk with actual private or resident RAM.
"""
from __future__ import annotations
from engine_run import *
from service_review import service,readrows,quant
from capacity import survey,needed_disk

def prepare(key,build,settings,until,repeats=2):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    slug(key);slug(build)
    must(1<=repeats<=6 and time.time()<until<=time.time()+86400,'budget')
    must(not any((p.info['name']or'').casefold()=='skul.exe' for p in psutil.process_iter(['name'])),'quiet entry')
    file=e/'核验/sharing-setup.json';proof=read(file)
    must(sha(d/'instances/2/prepared.json')==proof['shared']and sha(d/'instances/2-distinct/prepared.json')==proof['distinct'],'content setup')
    for k in ('1','2','2-distinct'):
        p=d/'instances'/k/'Skul'
        must(p.resolve()==p and not any((p/'BepInEx/plugins').iterdir()),'lane')
    budget=survey(d,e,samples=5);save(e/'work'/(key+'-capacity.json'),budget)
    must(budget['ceiling']>=2,'two starts do not fit')
    n=6000
    must(shutil.disk_usage(e).free//2**20>Guard().data_disk+4*needed_disk(n,960,repeats,2),'log envelope')
    script=e/'实验/tree01/slot01/actions.bin';replay_mask(script,n)
    jobs=[]
    for j,v in enumerate(('shared','distinct','distinct','shared')):
        tag=slug('%s_%02d'%(key,j))
        flags={**settings,'LAB_REPLICA':v,'LAB_CALLBACKS':'1','LAB_WARM':'1','LAB_RANDOM':'1'}
        jobs.append([tag,'--mode','full','--build',build,'--case','tree','--frames',str(n),'--batch','960','--threads','1',
                    '--repeats',str(repeats),'--slots','2','--tape','@runs/tree01/slot01/actions.bin','--extra',json.dumps(flags,separators=(',',':'))])
    save(e/'work'/(key+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
           design=sha(e/'基准/design02.json'),capacity=sha(here/'capacity.py'),tape=sha(script),code=sha(Path(__file__)),jobs=jobs,
           setup=sha(file),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},
           purpose='Two private processes, same contents and requested frames. Vary sharing of immutable file backing only. Compare simultaneous working set and unique residency, not disk bytes as RAM.'))
    print('FROZEN sharing',key,proof['assets'],proof['total_bytes'])

def simultaneous(path):
    points={};series=[];miss=0
    for row in readrows(path):
        p=row['processes']
        if len(p)!=2:continue
        t=row['at']
        warm=all(v['phase'].count('/')>=2 or v['phase']=='active'for v in p.values())
        if not warm:continue
        for k,v in p.items():
            if 'uss' in v:points[k]=(t,v)
            elif v.get('uss_unavailable'):miss+=1
        if len(points)==2 and all(t-a<=3.5 for a,b in points.values()):
            a,b=[v for _,v in points.values()]
            series.append(dict(age=max(t-q for q,v in points.values()),rss=a['resident']+b['resident'],unique=a['uss']+b['uss'],
                 shared_possible=a['shareable']+b['shareable'],commit=sum(v['private']for v in p.values()),sys_free=row['free']))
            points.clear()
    if not series:return dict(warnings=miss,n=0)
    return dict(n=len(series),warnings=miss,values=series,summary={k:quant([v[k]for v in series])for k in series[0]})
def review(key,label):
    root=envroot('SKUL_EVIDENCE')
    spec=read(root/'work'/(slug(key)+'.json'));data=[];raw={}
    must(sha(root/'核验/sharing-setup.json')==spec['setup'],'mapping source')
    for job in spec['jobs']:
        d=root/'实验'/slug(job[0]);q,r=service(d)
        opt=read(d/'manifest.json')['options'];a=opt['extra']['LAB_REPLICA']
        must(q['slots']==2 and opt['tape']['sha']==spec['tape'],'paired script')
        s=simultaneous(d/'resources.jsonl');raw[job[0]]=s
        row=dict(tag=job[0],arm=a,group=q['effective_active_hz'],within=q['intake_discrepancies'],samples=s['n'],startup=q['boot_s']['mean'],
           private=q['resources']['sum_private_peak_observed'],minimum=q['resources']['minimum']['available'],warm_overlap=q['overlap_fraction'])
        if s['n']:
            row.update({k:s['summary'][k]['median']for k in ['rss','unique','shared_possible','commit','sys_free']})
        data.append(row)
        print(job[0],a,round(row['private'],1),round(row.get('unique',0),1),round(row.get('shared_possible',0),1),row['samples'])
    folder=root/'核验'/slug(label);folder.mkdir()
    save(folder/'resident.json',dict(study=sha(root/'work'/(key+'.json')),measurements=data,raw=raw,program=sha(Path(__file__)),
        limits='Small crossover on one scene. Windows unique pages and RSS are sampled; shareable also covers libraries shared with non-study processes. System free is host-wide.'))
    print('PASS sharing supervision',len(data))
if __name__=='__main__':review(*sys.argv[1:3])
