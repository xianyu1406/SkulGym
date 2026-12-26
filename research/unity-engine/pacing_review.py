"""Check map-aware pacing, physical update work and the actual time seen by managed readers."""
from precontrol_gates import *
from entry_clock_review import extract,monitor,compare,projection,drift,geometry,at_prefix
from load_intervals import parse as load_trace,grade

def sources():
    return {k:sha(here/k)for k in ('precontrol_gates.py','pacing_review.py','load_intervals.py',
        'support/LoadPacing.cs.in','test_load_intervals.py','scene_trace.py','entry_clock_review.py','era_contrast.py')}
def seal(name,target):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');s=read(f)
    must(s['code']==gate_basis()and not(f.parent/(name+'-receipts')).exists()and
        all(not(e/'实验'/r[0]).exists()for r in s['jobs']),'unissued scope')
    save(e/'核验'/(slug(target)+'.json'),dict(created=stamp(),source=sha(f),checks=sources(),
         primary='Relative to a real paced preparation, test simultaneous alignment of mean pre-action native physics count (within 10% or 2 steps) and Unity update count (within 25% or 3 updates).',
         secondary='At least 10% shorter preparation than the paced reference and at most 5% slower than the prior accelerated environment. Require true waiting and virtual reads in both hybrid runs, reference actual wait and <=62 Hz, legal entry profile, full observed controls, no protection alert.',
         scope='Extension only for a mechanism study. Not a deployment gate. Compare the absolute first change, game RNG and full visible projections independently; preserving only the initial summary cannot prove equal behavior. No speedup claim based on fewer updates.'))
    print('SEALED',target)
def review(name,plan,out):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');s=read(f)
    proof=e/'核验'/(slug(plan)+'.json');spec=read(proof)
    book=f.parent/(name+'-receipts');tag=next(iter(s['versions']));sig=s['versions'][tag]
    must(read(book/'protocol.json')['protocol']==sha(f)==spec['source']and spec['checks']==sources()and s['scripts']==checked_sources()
         and s['code']==gate_basis()and sha(d/'builds'/tag/'bin/SkulGym.dll')==sig,'versions')
    rows=[];results=[];pairs=[]
    for block in s['cases']:
        items=[];traces=[];ref=Trace(e/'实验'/block['source']/'slot01');keys=ref.recording/'actions.bin'
        for arm in block['arms']:
            job=s['jobs'][len(rows)];k=job[0];root=e/'实验'/k
            file=book/(k+'.json');v=read(file)
            must(v['exit']==0 and len(v['hashes'])==4 and all(sha(root/a)==x for a,x in v['hashes'].items()),'receipt')
            m=read(root/'manifest.json');cfg=m['options']['extra'];treatment,gate=KEYS[arm]
            must(s['assignments'][k]==arm and cfg['LAB_WAIT_SETUP']==gate and cfg['LAB_RESET_CLOCK']==treatment
                 and cfg['LAB_LOAD_TEST']=='passive'and cfg==json.loads(job[job.index('--extra')+1])
                 and m['case']==ref.spec['case']and sha(keys)==s['inputs'][k],'design')
            z,tset=inspect_one(root,keys,sig,1,block['n']);t=tset[0];w=extract(t,'passive')
            a,metrics=monitor(t,treatment,w);geom=geometry(t.slot,'original')
            file0=t.slot/'load-intervals.bin';p=load_trace(file0.read_bytes())
            must(p['updates']==a['visits'] and p['first']==a['first']and p['last']==a['last'] and
               p['restricted']==(gate=='missing') and p['observation_s']<=metrics['real_s']+.02,'synchronized clocks')
            must(not geom['skipped']and not w['writes'] and z['callbacks']==t.num,'neutral')
            other=drift(t,ref);diagnostic=compare(t,ref,min(t.num,ref.num))
            must(not diagnostic['mask']['count'],'controls')
            diff=diagnostic['pose_and_progress']['first']
            summary=dict(arm=arm,identity=sha(file),updates=metrics['frames'],fixed=metrics['native'],seconds=metrics['real_s'],
                    missing=p['missing'],wait=p['waited_s']+metrics['new_wait_s'],virtual_reads=metrics['reader_count'],
                    first_trajectory_mismatch=diff if diff is not None else t.num,complete=z['finished'],profile=not other,
                    safe=not z['alarms']and not z['page_growth'])
            items.append(summary);traces.append(t)
            rows.append(dict(name=k,case=block['case'],core=summary,clock=a,metrics=metrics,delays=p,
                   events=[v for v in w['reset_events']if v['step']==0],reset_reads=w['reset_changes'],clock_evidence=sha(file0),
                   origin=at_prefix(t,t.num),differences=other,donor=diagnostic,results=z))
            print(k,arm,metrics['frames'],metrics['native'],round(metrics['real_s'],4),p['missing'],p['waits'],diff,flush=True)
        result=grade(items,s['pilot'])
        results.append(dict(case=block['case'],**result))
        for j,l in combinations(range(len(traces)),2):
            u,v=traces[j],traces[l]
            pairs.append(dict(case=block['case'],ordinals=[j,l],arms=[items[j]['arm'],items[l]['arm']],
                direct=compare(u,v,min(u.num,v.num)),projection=projection(u,v)))
        print('MEASURE',block['case'],result['qualified'],result['ratios'],flush=True)
    must(len(rows)==len(s['jobs']),'retained all attempts')
    save(e/'核验'/(slug(out)+'.json'),dict(precondition=sha(proof),program=sig,pilot=s['pilot'],source=sha(f),code=sources(),
         extend=s['pilot'] and all(t['qualified']for t in results),records=rows,studies=results,pairs=pairs,
         scope='Readiness affects how many real updates Unity executes during asynchronous work, including while scaled time is paused. Never use the changed amount of work as a fixed-work speedup.'))
if __name__=='__main__':
    if sys.argv[1]=='seal':seal(*sys.argv[2:4])
    else:review(*sys.argv[1:4])
