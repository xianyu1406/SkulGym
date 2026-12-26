"""Read all attempts for frozen engineering cohorts including supervision stops.
The ledger accounts for observed local costs and missing controls; it does not use a proxy win.
"""
from engine_run import *
from evidence import readrows
from collections import Counter

STUDIES=('memory_screen26 fixed_climb26 fixed_peak26 castle_memory26 raw_worker26 raw_pair26 '
         'core_crossover26 core_epoch26 pure_census26 pure_steady26 draw_audit26 draw_pair26 '
         'geometry_bands26 raw_wide26 raw_peak26 pure_scripts26 seven_original26 eight_original26 '
         'high_repeat26 phase_eight26 phase_nine26 raw_boot26 one_nine26 pipelined26 raw_fast8_26').split()

def conditions(spec):
    if 'schedule'in spec:return [dict(label=q['label'],build=q['build'],width=q['slots'],frames=q['frames'])for q in spec['schedule']]
    return [dict(label=q[0],build=q[q.index('--build')+1],width=1,frames=int(q[q.index('--frames')+1]))for q in spec['jobs']]
def real(e,study,block):
    h=e/'实验'/slug(block['label']);f=e/'work'/(slug(study)+'.json')
    b=e/'work'/(study+'-receipts')
    q=block['label'];check=b/(q+'.json');entry=b/(q+'.entry.json')
    base=dict(study=study,key=q,compiled=block['build'],width=block['width'],limit=block['frames'],study_id=sha(f))
    if not h.exists():
        must(not check.exists(),'receipt without folder')
        return dict(**base,closure='blocked'if entry.exists()else'unstarted',starts=0,steps=0,confirmed=0,observed=0,probes=0,
             admission=sha(entry)if entry.exists()else None)
    must(check.is_file(),'work not closed')
    receipt=read(check);safe=read(h/'safety.json');m=read(h/'manifest.json');opts=m['options']
    must(safe['no_clients']and safe['save_unchanged']and safe['original_binaries_unchanged']and
         sha(h/'resources.jsonl')==safe['resources']and all(sha(h/p)==z for p,z in
         receipt.get('receipts',receipt.get('hashes',receipt.get('files',{}))).items()),'receipt')
    must(opts['build']==block['build']and opts['slots']==block['width']and opts['frames']==block['frames'],'allocation')
    rows=list(readrows(h/'resources.jsonl'))
    exits=[read(p)for p in h.glob('slot*/exit.json')];launched=[x for x in exits if x['code']is not None]
    clean=[x for x in launched if x['code']==0 and not x['forced']and x['removed']and x['profile_same']and x['exited']]
    must(len(launched)==safe['admissions']==len(clean)and len(exits)==opts['slots'],'client ownership')
    success=not receipt.get('code',receipt.get('exit'))and (h/'timing.json').is_file()and not safe['faults']
    proof=[read(p)for p in h.glob('denied-*.json')]
    alarms=Counter(c for p in proof for c in p.get('why',[]));n=0;phys=0;probed=0
    if success:
        packet=read(h/'timing.json');n=packet['frames']
        must(n==sum(z['frames']for x in packet['records']for z in x['records']),'timing')
        for a in packet['records']:
            folder=h/('slot%02d'%a['slot'])
            for j,z in enumerate(a['records']):
                frames=z['frames'];src=folder/('meter-%03d.f64'%j)
                if not src.exists():continue
                size=len(src.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()[0].split())
                must(src.stat().st_size==frames*8*size,'row count')
                import numpy as np
                array=np.memmap(src,dtype='<f8',mode='r').reshape(-1,size)
                must(np.all(array[:,11]-array[:,1]==1)and np.all(array[:,12]>=array[:,3]),'native updates')
                phys+=int((array[:,12]-array[:,3]).sum());probed+=frames
                del array
        closure='closed'
    else:
        must(not list(h.glob('slot*/meter-*.f64'))and not(h/'timing.json').exists(),'inspect partial gameplay history')
        closure='stopped_before_control'
    samples=Counter();cpu={};minima={};peak=0;maxgroup=0;summed=0
    for z in rows:
        n_live=len(z['processes']);samples[n_live]+=1;maxgroup=max(maxgroup,n_live)
        for field in ('available','free','gpu_free','system_disk'):minima[field]=min(z[field],minima.get(field,2**31))
        summed=max(summed,sum(p['private']for p in z['processes'].values()))
        for t in z['processes'].values():
            peak=max(peak,t['peak_private']);cpu[t['pid']]=max(cpu.get(t['pid'],0.),t['cpu'])
    return dict(**base,mode=opts['mode'],closure=closure,starts=len(launched),confirmed=len(clean),steps=n,physics=phys,probes=probed,
        observed=maxgroup,resource_samples=len(rows),active_seconds=packet['interval']if success else None,group_seconds=safe['elapsed'],
        recorded_seconds=receipt.get('elapsed',receipt.get('wall')),private=peak,combined=summed,protect=sha(h/'safety.json'),
        callback_alerts=len(safe['faults']),host_holds=dict(alarms),cpu_observed=sum(cpu.values()),minima=minima,
        page_delta=max((v['page_total']-rows[0]['page_total']for v in rows),default=0),write=sha(check))
def sum_scope(data):
    launched=[r for r in data if r['starts']]
    total=lambda k:sum(r.get(k)or 0 for r in data)
    modes={}
    for mode in sorted({r['mode']for r in launched}):
        v=[r for r in launched if r['mode']==mode]
        modes[mode]={k:sum(a.get(k,0)for a in v)for k in ('steps','starts','probes','confirmed','group_seconds','cpu_observed')}
    return dict(planned_groups=len(data),groups=dict(Counter(x['closure']for x in data)),max_concurrent=max(x['observed']for x in data),
        on_host=total('starts'),clean_exits=total('confirmed'),controls=total('steps'),witnesses=total('probes'),fixed=total('physics'),
        group_s=total('group_seconds'),observed_cpu_s=total('cpu_observed'),activities=modes,
        peak_private=max(v.get('private',0)for v in data),aggregated=max(v.get('combined',0)for v in data),samples=total('resource_samples'),
        page_growth=max(x['page_delta']for x in launched),minimum={k:min(r['minima'][k]for r in launched)for k in ('available','free','gpu_free','system_disk')})
def account(key,studies):
    e=envroot('SKUL_EVIDENCE');records=[];hashes={};labels=set()
    for name in studies:
        f=e/'work'/(slug(name)+'.json');hashes[name]=sha(f)
        for block in conditions(read(f)):
            must(block['label']not in labels,'duplicate client group');labels.add(block['label'])
            records.append(real(e,name,block))
    sums=sum_scope(records)
    save(e/'核验'/(slug(key)+'.json'),dict(program=sha(Path(__file__)),protocols=hashes,episodes=records,summary=sums,
        note='Distinct client starts and busy periods only. Observed CPU is a sampled lower bound. Includes preparation failures and technical stops. Offline processing energy, compilation and wall time before admission are not charged as gameplay. Active cohorts can overlap internally.'))
    print(json.dumps(sums))
if __name__=='__main__':account(sys.argv[1],sys.argv[2:]or STUDIES)
