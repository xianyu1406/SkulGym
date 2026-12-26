"""Verify the startup clock against the independent per-update trace and episode receipt."""
from entry_clock_trial import *
from reset_account import validate,compare_arms
from scene_review import extract
from route_prefix import compare,at_prefix
from engine_only_review import projection
from null_draw_review import inspect as geometry
import csv,struct

def reading(path):
    with path.open(encoding='utf-8-sig')as h:
        rows=list(csv.DictReader(h,delimiter='\t'))
    must(len(rows)==1,'single session')
    return rows[0]
def monitor(t,role,obs):
    src=t.slot/'before-control.tsv';series=reading(src);epoch=reading(t.slot/'epoch-000.tsv')
    floats='initialReal initialUnscaled handoffReal handoffUnscaled time0 time1 fixed0 fixed1'.split()
    row={k:(v if k=='mode'else float(v)if k in floats else int(v))for k,v in series.items()}
    derived=validate(row)
    must(row['mode']==role and row['last']==t('unity')[0] and row['time1']==t('time64')[0]and
         row['fixed1']==t('fixed64')[0]and derived['frames']==obs['reset_updates'],'real entry witness')
    must(row['handoffReal']==float(epoch['managedStart'])and row['handoffUnscaled']==float(epoch['unscaledStart'])
        and int(epoch['frames'])==t.num and abs(derived['real_s']-obs['reset_seconds'])<.1,'handoff chronology')
    must(np.all(np.abs(t('capture32')-1./60)<1.e-7)and np.all(np.diff(t('unity'))==1),'active clock')
    cmp=reading(t.slot/'entry-compare.tsv')
    must(cmp['mode']==role and cmp['frameOk']==cmp['clockOk']=='True','frame and Unity capture')
    bits=lambda value:struct.unpack('<i',struct.pack('<f',value))[0]
    f32=lambda value:struct.unpack('<f',struct.pack('<f',value))[0]
    elapsed=f32(derived['frames']/60.)
    facts=dict(r0=bits(row['initialReal']),u0=bits(row['initialUnscaled']),elapsed=bits(elapsed),
       actualR=bits(row['handoffReal']),actualU=bits(row['handoffUnscaled']),
       wantedR=bits(row['initialReal']+elapsed),wantedU=bits(row['initialUnscaled']+elapsed))
    must(all(int(cmp[k])==v for k,v in facts.items()),'independently rounded clock values')
    legacy=None
    if role=='simulation':
        must(facts['actualR']==facts['wantedR']and facts['actualU']==facts['wantedU'],'clock readback')
        legacy=bool(cmp['oldR']=='True'or cmp['oldU']=='True')
    derived['legacy_difference']=legacy
    derived['attestation']=sha(t.slot/'entry-compare.tsv')
    return row,derived

PROFILE='frame chapter room map seed traits difficulty tech items skull nextSkull hp maxHp gold bones unlocked darkQuartz rookie'.split()

def drift(t,ref):
    x=read(t.folder/'entry.json');y=read(ref.folder/'entry.json')
    must(all(k in x and k in y for k in PROFILE),'profile coverage')
    return [k for k in PROFILE if x[k]!=y[k]]+(['sensorError'] if x.get('sensorError')else [])

def dependencies():
    return {k:sha(here/k)for k in ['entry_clock_review.py','reset_account.py','test_reset_account.py',
             'scene_review.py','scene_trace.py','route_prefix.py','entry_clock_trial.py','support/BeforeControl.cs.in']}
def pre(name,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p)
    must(not (p.parent/(name+'-receipts')).exists() and s['code']==definition() and all(not(e/'实验'/job[0]).exists()for job in s['jobs']),'unstarted')
    save(e/'核验'/(slug(out)+'.json'),dict(at=stamp(),frozen=sha(p),versions=dependencies(),inputs=len(s['jobs']),
        question='How far from paced initialization are the previous wall-based startup and a continuous managed clock at the first action? Can initialization cost fall without forcing readiness or changing physics?',
        design='Same native seed and all callbacks. Two repeats per arm on one 1600-control prefix initially. The paced reference changes pacing only during setup; it is not an unmodified retail player. Count activation frames and CPU separately. Extension requires legal stable reset summary, measured clock readers, observed pacing at most 62 Hz and actual wait, full actions and shutdown, at least 50% smaller absolute gap in mean update count to paced reference and at least 10% less mean startup wall time than current.',
        failure='A synthetic test initially changed one of two times and incorrectly expected rejection at the mean threshold. Revised the test for the true two-sample mean before measurements. No acceptance threshold or live trial was changed.'))
    print('FROZEN',out)
def review(name,frozen,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');s=read(p);book=p.parent/(name+'-receipts')
    preflight=e/'核验'/(slug(frozen)+'.json');g=read(preflight)
    must(read(book/'protocol.json')['protocol']==sha(p)==g['frozen']and s['code']==definition()and
         s['host']==checked_sources()and g['versions']==dependencies(),'protocol')
    build=next(iter(s['versions']));sig=s['versions'][build]
    must(sha(envroot('SKUL_LAB')/'builds'/build/'bin/SkulGym.dll')==sig,'binary')
    rows=[];studies=[];paired=[]
    for block in s['cases']:
        reference=Trace(e/'实验'/block['run']/'slot01');keys=reference.recording/'actions.bin'
        traces=[];items=[]
        for arm in block['arms']:
            job=s['jobs'][len(rows)];k=job[0];path=e/'实验'/k;r=book/(k+'.json');v=read(r)
            must(v['exit']==0 and len(v['hashes'])==4 and all(sha(path/a)==x for a,x in v['hashes'].items()),'receipt')
            m=read(path/'manifest.json');options=m['options']['extra']
            must(s['assignments'][k]==arm==options['LAB_RESET_CLOCK']and options['LAB_LOAD_TEST']=='passive'and
                 options==json.loads(job[job.index('--extra')+1])and block['digest']==sha(keys)==s['inputs'][k] and
                 m['case']==reference.spec['case'],'allocation')
            stats,all_traces=inspect_one(path,keys,sig,1,block['steps']);t=all_traces[0]
            trace=extract(t,'passive');values,metrics=monitor(t,arm,trace)
            native=geometry(t.slot,'original');must(native['skipped']==0 and trace['writes']==0,'no other intervention')
            delta=drift(t,reference);commands=compare(t,reference,min(t.num,reference.num))
            must(commands['mask']['count']==0 and stats['callbacks']==t.num,'actual masks')
            summary=dict(sample=sha(r),mode=arm,reading=values,reset_updates=trace['reset_updates'],complete=stats['finished'],
                       profile=not delta,guard=not stats['alarms']and not stats['page_growth'])
            marks=[x for x in trace['reset_events']if x['step']==0]
            entry=dict(label=k,case=block['case'],summary=summary,derived=metrics,observations=marks,
                       reset_changes=len(trace['reset_changes']),witness=trace['identity'],presentation=native['receipt'],
                       epoch=sha(t.slot/'epoch-000.tsv'),check=sha(t.slot/'before-control.tsv'),
                       initial=at_prefix(t,t.num),entry_changes=delta,commands=commands,measures=stats)
            rows.append(entry);items.append(summary);traces.append(t)
            print(k,arm,metrics['frames'],round(metrics['real_s'],4),round(metrics['observed_hz'],1),metrics['reader_count'],delta,flush=True)
        data=compare_arms(items);studies.append(dict(case=block['case'],**data))
        for j,l in combinations(range(len(traces)),2):
            a,b=traces[j],traces[l]
            paired.append(dict(case=block['case'],arms=[items[j]['mode'],items[l]['mode']],index=[j,l],
             common=compare(a,b,min(a.num,b.num)),projection=projection(a,b)))
        print('RESET',block['case'],data['extension_gate'],data['gap_reduction'],data['actual_reset_time_ratio'])
    must(len(rows)==len(s['jobs']),'all preassignments')
    data=dict(study=sha(p),conditions=sha(preflight),code=dependencies(),program=sig,pilot=s['pilot'],
            eligible_to_extend=bool(s['pilot'] and all(x['extension_gate']for x in studies)),
            rows=rows,studies=studies,pairs=paired,scope='Only reset seconds, clocks, managed call coverage and their relationship to observed native updates. No artificial frames, forced map, sequence truncation, substitution of result or gameplay speedup by definition.')
    save(e/'核验'/(slug(out)+'.json'),data)
if __name__=='__main__':
    if sys.argv[1]=='prepare':pre(*sys.argv[2:4])
    else:review(*sys.argv[1:4])
