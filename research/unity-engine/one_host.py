"""One-shot capacity check and worker in the SAME short-lived Python process.
This reduces private supervisor overhead only. Game logic and all guards are shared.
"""
import io,contextlib,traceback
from wide_clients import *

def setup(key,width,until):
    must(width in (7,8,9),'calibrated widths')
    parents=['raw_peak26_report','seven_original26_report','eight_original26_report','phase_eight26_report']
    sources=['ninth_clone26','nine_guard26']
    e=envroot('SKUL_EVIDENCE')
    must((here/'fork.json').is_file()and here.parent==envroot('SKUL_LAB')/'temp','use the isolated fork')
    gatefile=read(here/'fork.json')
    must(gatefile['source']['one_host.py'][1]==sha(Path(__file__))and
         all(sha(here/k)==v[1]for k,v in gatefile['source'].items()),'runtime identity')
    for src in sources:must((e/'核验'/(src+'.json')).is_file(),'prepared')
    name=slug(key)
    anchor=read(e/'核验'/('wide_tree26.json'))
    must(anchor['signature']['case']=='tree'and anchor['signature']['frames']==6000,'unchanged scope')
    # Use the identical phase-aware allocation code and put the one-host
    # declaration in its own immutable receipt before attempting admission.
    schedule(name,[width],'wide_tree26',until,parents)
    save(e/'work'/(name+'.host.json'),dict(at=stamp(),program=sha(Path(__file__)),runtime=sha(here/'fork.json'),
       evidence={s:sha(e/'核验'/(s+'.json'))for s in sources},allocation=sha(e/'work'/(name+'.json')),width=width,
       definition='One coordinator. Serial title gate, double-sampled host checks, no change in reservation or telemetry.'))
def go(name):
    e,p,s,r,book=sources(name,0)
    receipt=read(p.with_suffix('.host.json'))
    must(receipt['allocation']==sha(p)and receipt['program']==sha(Path(__file__))and receipt['runtime']==sha(here/'fork.json')and
         len(s['schedule'])==1 and r['slots']==receipt['width']and all(sha(e/'核验'/(k+'.json'))==v for k,v in receipt['evidence'].items()),'one group')
    for k in ENV_KEYS:os.environ.pop(k,None)
    must(not MODES[r['setting']],'unchanged defaults')
    book.mkdir()
    current=psutil.Process()
    startup=current.memory_info().private/M
    k=r['label'];v=prescreen(s,r)
    save(book/(k+'.entry.json'),dict(v,protocol=sha(p),index=0))
    if not v['allowed']:print('HELD',0,k,v['windows'][-1]['tests'][-1],flush=True);return
    print('START',0,k,stamp(),flush=True)
    before=current.memory_info().private/M
    start=time.perf_counter();output=io.StringIO();code=0;diagnostic=None
    try:
        with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):worker(name,0)
    except Exception as ex:
        code=1;diagnostic=type(ex).__name__;traceback.print_exc(file=output)
    elapsed=time.perf_counter()-start;h=e/'实验'/k
    (book/(k+'.out')).write_text(output.getvalue(),encoding='utf8')
    save(book/(k+'.json'),dict(study=sha(p),at=stamp(),code=code,elapsed=elapsed,failure=diagnostic,
       launcher=sha(Path(__file__)),host=sha(p.with_suffix('.host.json')),private_mib=[startup,before,current.memory_info().private/M],
       peak_private=current.memory_info().peak_pagefile/M,
       files={v:sha(h/v)for v in ('timing.json','manifest.json','preflight.json','safety.json','launch-window.json')if(h/v).exists()}))
    if code:print('INCOMPLETE',k,diagnostic,flush=True);return
    q=examine_wide(name,0);save(book/(k+'.verified.json'),q)
    must(q['match'],'preserved divergence')
    print('PASS COMPLETE',name,r['slots'],q['results']['inputs'],round(q['results']['rate'],1),stamp())
if __name__=='__main__':
    if sys.argv[1]=='setup':setup(sys.argv[2],int(sys.argv[3]),float(sys.argv[4]))
    elif sys.argv[1]=='start':go(sys.argv[2])
    elif sys.argv[1]=='check':review_wide(sys.argv[2])
    else:raise ValueError('task')
