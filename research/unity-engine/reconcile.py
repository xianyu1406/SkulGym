"""Explicitly amend one finite protocol after a documented *pre-input* interruption.
Never overwrite a launch, or retry a played-out result. A registered assignment gets
one new name; the original failure and original evidence remain in the cost ledger.
"""
from engine_run import *
from capacity import survey

def receipt(base,study,label):
    p=base/'work'/(slug(study)+'.json');r=p.parent/(study+'-receipts')
    must(read(r/'protocol.json')['protocol']==sha(p),'changed source protocol')
    item=read(r/(slug(label)+'.json'))
    home=base/'实验'/label
    must(item['label']==label and all(sha(home/key)==x for key,x in item['hashes'].items()),'receipt')
    return item

def recover(key,tail,summary,position):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');work=e/'work'
    src=work/(slug(key)+'.json');tx=read(src)
    path=work/(slug(tail)+'.json');join=work/(slug(summary)+'.json')
    must(not path.exists()and not join.exists(),'new names required')
    rows=tx['jobs'];bad=rows[position][0];space=e/'实验'/bad
    for job in rows[:position]:
        r=receipt(e,key,job[0])
        must(r['exit']==0 and 'timing.json'in r['hashes'],'incomplete previous run')
    problem=receipt(e,key,bad);s=read(space/'safety.json')
    must(problem['exit']!=0 and not(space/'timing.json').exists()and s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged'],'unverified stop')
    for seat in space.glob('slot*'):
        must(not list(seat.glob('e*/entry.json'))and not list(seat.glob('meter*.f64'))and not(seat/'actions.bin').exists(),'interrupted after inputs')
    must(not any((e/'实验'/j[0]).exists() for j in rows[position+1:]),'later assignment already started')
    must(tx['driver']==sha(here/'engine_run.py')and tx['guard']==sha(here/'resources.py') and tx['capacity']==sha(here/'capacity.py'),'revision')
    for row in rows:
        if '--tape'in row:
            script=row[row.index('--tape')+1]
            if 'blocks'in tx:
                block=next(r for r in tx['blocks'] if r['case']==row[row.index('--case')+1])
                must(script.startswith('@runs/')and sha(e/'实验'/script[6:])==block['sha'],'input tape')
    safe=survey(d,e,samples=10,delay=.4)
    must(safe['ceiling']>=1 and all(r['facts']['available']>6900 for r in safe['readings']),'wait for stable headroom')
    fix=slug(bad+'r');must(not(e/'实验'/fix).exists(),'alternate name occupied')
    updated=[list(row)for row in rows];updated[position][0]=fix
    amendment=dict(original=key,first_failed=bad,position=position,source=sha(src),preserved_failure=sha(space/'safety.json'),
        annotation='External commit pressure during startup. Retain all successes including earlier participant in the affected block. Report a sensitivity excluding the entire interrupted block.',
        fitness=safe,dispatcher=sha(Path(__file__)),observed=stamp())
    rest={k:v for k,v in tx.items()if k not in ('blocks','jobs')}
    rest.update(jobs=updated[position:],amendment=amendment,issued=stamp())
    save(path,rest)
    combined={**tx,'amendment':amendment,'continuation':tail,'continuation_hash':sha(path),'jobs':updated,
              'receipts':{row[0]:key if i<position else tail for i,row in enumerate(updated)}}
    save(join,combined)
    print('RECOVERY PLAN',key,'finished',position,'before input',bad,'unstarted',len(rows)-position-1,'remaining',len(rest['jobs']))

def register(e,key,manifest):
    if 'amendment'not in manifest:return
    q=manifest['amendment'];work=e/'work';head=work/(slug(q['original'])+'.json')
    tail=work/(slug(manifest['continuation'])+'.json')
    must(sha(head)==q['source']and sha(tail)==manifest['continuation_hash'],'recovery version')
    source=read(head);index=q['position'];before=source['jobs']
    must(len(before)==len(manifest['jobs'])and source['blocks']==manifest['blocks'],'assignment')
    for i,(prev,row)in enumerate(zip(before,manifest['jobs'])):
        must(prev[1:]==row[1:]and prev[0]+('r'if i==index else'')==row[0],'changed conditions')
        must(manifest['receipts'][row[0]]==(q['original']if i<index else manifest['continuation']),'provenance')
    must(read(tail)['jobs']==manifest['jobs'][index:]and sha(e/'实验'/q['first_failed']/'safety.json')==q['preserved_failure'],'original retained')
if __name__=='__main__':recover(*sys.argv[1:4],int(sys.argv[4]))
