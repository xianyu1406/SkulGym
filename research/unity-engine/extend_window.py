"""Create a finite new scheduling window for unchanged, never-started rows.
No results are replaced, including earlier refusals. No game is started here.
"""
from engine_run import *
from cadence_continuation import check_version,index
from reconcile import receipt

def renew(cut,part,key,joined,deadline):
    e=envroot('SKUL_EVIDENCE');work=e/'work';lab=envroot('SKUL_LAB')
    old=work/(slug(cut)+'.json');remaining=work/(slug(part)+'.json')
    a=read(old);b=read(remaining)
    must(time.time()<deadline<=time.time()+86400 and time.time()>b['until'],'only expired windows')
    must(not (work/(slug(key)+'.json')).exists()and not (work/(slug(joined)+'.json')).exists(),'new windows only')
    must(not (work/(part+'-receipts')).exists()and not(work/(part+'.log')).exists(),'old tail already entered')
    must(a['tail']==sha(remaining)and a['summary_only'],'source and tail fingerprints')
    check_version(e,a);check_version(e,b)
    must(a['guard']==b['guard']and a['versions']==b['versions']and
        sha(work/(a['capture_name']+'.json'))==a['capture'],'original conditions')
    lookup=index(e,a,cut);offset=len(a['jobs'])-len(b['jobs'])
    must(offset>=0 and b['jobs']and a['jobs'][offset:]==b['jobs'],'no missing row')
    for j,cmd in enumerate(a['jobs']):
        tag=slug(cmd[0])
        must(cmd[cmd.index('--mode')+1]=='full'and ('--slots'not in cmd or cmd[cmd.index('--slots')+1]=='1'),'single fixed controls')
        source=cmd[cmd.index('--tape')+1]
        must(source.startswith('@runs/')and sha(e/'实验'/source[6:])==a['input_sha'][tag],'tape identity')
        if j<offset:
            rec=receipt(e,lookup[tag],tag)
            must(rec['exit']==0 and 'timing.json'in rec['hashes'],'prefix complete')
            q=read(e/'实验'/tag/'safety.json')
            must(q['no_clients']and q['save_unchanged']and q['original_binaries_unchanged']and not q['faults'],'closed prefix')
        else:
            must(not(e/'实验'/tag).exists()and lookup[tag]==part and b['input_sha'][tag]==a['input_sha'][tag]and b['roles'][tag]==a['roles'][tag],'dispatch conflict')
            lookup[tag]=key
    for x in a.get('amendments',[]):
        f=e/'实验'/x['refused']
        must(sha(f/'safety.json')==x['record']and sha(f/'preflight.json')==x['preflight']and not read(f/'safety.json')['admissions'],'original refusal')
    tx=dict(b,issued=stamp(),until=deadline,window=dict(source=sha(old),tail=sha(remaining),previous_end=b['until'],
           client_limit=1,code=sha(Path(__file__)),reason='Resume same frozen inputs after a user pause. No resampling.'))
    must(not any((q/'STOP').exists()for q in (lab,e)),'paused')
    q=work/(key+'.json');save(q,tx)
    follow=dict(a,until=deadline,issued=stamp(),window=tx['window'],tail=sha(q),provenance=lookup)
    save(work/(joined+'.json'),follow)
    print('FROZEN',key,'unchanged',len(b['jobs']),'preserved',offset,'combined',joined)
if __name__=='__main__':renew(*sys.argv[1:5],float(sys.argv[5]))
