"""Check all controlled-input receipts and prove formal-study files remained frozen."""
from engine_run import *
from collections import Counter
def verify(panel):
    e=envroot('SKUL_EVIDENCE');w=envroot('SKUL_LAB')
    root=e/'核验'/slug(panel)
    base=read(e/'基准/controller.json')
    must(all(sha(w/'stage9b'/k)==v for k,v in base['files'].items()),'frozen agent')
    if 'SKUL_REGISTER'in os.environ:
        must(sha(envroot('SKUL_REGISTER')/'studies/nncontrast01/STOP')==base['legacy_stop'],'formal study')
    tx=read(e/'work'/(panel+'.json'))
    pres=e/'work'/(panel+'-receipts')
    receipt=read(pres/'protocol.json')
    must(receipt['protocol']==sha(e/'work'/(panel+'.json'))and receipt['driver']==tx['driver'],'protocol changed')
    design=read(e/'基准/design02.json')
    sources=read(root/'source_tapes.json')
    table=read(root/'paired.json');frames=0;programs=Counter();reads=Counter()
    phases=Counter()
    for row in table['records']:
        j=next(i for i,d in enumerate(sources['entries'])if d['case']==row['case'])
        entry=sources['entries'][j];f=entry['source']
        tape=e/'实验'/f/'slot01/actions.bin';must(sha(tape)==entry['tape'],'tape')
        tag=panel+'_'+str(j+1).zfill(2)+row['arm']
        d=e/'实验'/tag
        p=d/'slot01';s=read(p/'admission.json');a=read(d/'preflight.json')
        program=read(d/'manifest.json')
        must(program['case']==design['cases'][row['case']]and program['driver']==tx['driver']==a['driver'],'conditions')
        must(a['monitor']==tx['guard']and a['baseline']==base['identity']and not a['denied'],'guard')
        must(program['options']['tape']['sha']==entry['tape'],'input')
        must(sha(p/'start.json')==entry['profile'],'profile')
        programs[s['dll']]+=1
        start=read(p/'e000/entry.json');out=read(p/'e000/result.json')
        req=program['case']['request'];expected={k:req[k]for k in ('seed','difficulty','traits')}
        must(all(start[k]==v for k,v in expected.items()),'intro')
        pick='A' if row['arm'][0]=='a'else'B'
        must(row['frames']==out['frames']and row['terminal']==out['terminal'],'final')
        frames+=row['frames'];reads[pick]+=row['frames']
        phases[str(req['difficulty'])]+=1
    must(len(programs)==1 and len(table['records'])==len(tx['jobs'])==96,'identical controller')
    out=dict(raw_inputs=frames,programs=programs,arms=reads,levels=phases,agent=base['identity'],controller_files=len(base['files']),
             manifest=sha(root/'source_tapes.json'),protocol=receipt['protocol'],summary=sha(root/'effects.json'),paired=sha(root/'paired.json'))
    dest=root/'crosscheck.json'
    if dest.exists():must(read(dest)==out,'derived artifacts changed')
    else:save(dest,out)
    print('PASS complete settings, programs, frozen weights, recorded inputs',frames,dict(reads),dict(phases))
if __name__=='__main__':verify(sys.argv[1])
