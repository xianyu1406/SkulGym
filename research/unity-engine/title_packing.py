"""Represent a single ten-run dose block in the sealed executor's four-row tape index."""
from engine_run import *
from title_residual import PILOT, binding
from same_input_panel import checked_sources

def verify(data,e):
    k=data['packing'];old=e/'work'/(slug(k['unissued'])+'.json')
    snapshot=e/'核验'/(k['unissued']+'_protocol.json')
    orig=read(old)
    must(sha(old)==k['source']==read(snapshot)['schedule'] and sha(snapshot)==k['before'],'assignment before packaging')
    must(data['code']==binding()and data['sources']==checked_sources() and
         k['packer']==sha(Path(__file__))and k['review']==sha(here/'title_response.py'),'method scope')
    must(orig['pilot']and len(orig['blocks'])==1 and tuple(orig['blocks'][0]['order'])==PILOT and
         len(orig['jobs'])==len(PILOT)==10 and len(data['blocks'])==3,'one pilot')
    must(orig==dict({key:value for key,value in data.items()if key!='packing'},blocks=orig['blocks']),'frozen schedule')
    for i,row in enumerate(data['jobs']):
        case=data['blocks'][i//4]
        must(case==orig['blocks'][0]and row[row.index('--case')+1]==case['case']and
          sha(e/'实验'/case['reference']/'slot01/actions.bin')==case['sha']and data['roles'][row[0]]==PILOT[i],'source')
    must(not (e/'work'/(k['unissued']+'-receipts')).exists(),'original not launched')
    return orig['blocks']

def plan(original,fresh):
    e=envroot('SKUL_EVIDENCE');old=e/'work'/(slug(original)+'.json')
    snapshot=e/'核验'/(original+'_protocol.json');data=read(old)
    must(not any((e/'实验'/row[0]).exists()for row in data['jobs'])and time.time()<data['until'],'unstarted')
    data['packing']=dict(unissued=original,source=sha(old),before=sha(snapshot),packer=sha(Path(__file__)),
                         review=sha(here/'title_response.py'),issued=stamp(),
                         note='Preflight detected executor assumes four jobs per tape entry. Repeat the same tape reference three times for 10 preassigned commands. No change to job IDs, ordering, time interventions, endpoint or analysis thresholds.')
    data['blocks']*=3
    verify(data,e)
    save(e/'work'/(slug(fresh)+'.json'),data)
    print('VERIFIED',fresh,len(data['jobs']),'original commands')
if __name__=='__main__':plan(*sys.argv[1:3])
