"""Measure the selected engineering candidate on the same isolated, ephemeral CPU optimizer."""
from engine_run import *
from journal_trial import options
from sampling_trial import conditions
from trials import request
from confirmation_review import price
from types import SimpleNamespace
from collections import defaultdict
from session_health import scan
from scratch import recording_root

def plan(key,choice,build,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');source=e/'work'/(slug(choice)+'.json');selected=read(source)
    must(selected['choice']['transactions']=='both'and not selected['choice']['index'],'this design measures the non-indexed candidate')
    folder=d/'builds'/slug(build);instrumented=d/'builds'/slug(selected['implementation'])
    v=read(folder/'manifest.json');s=read(instrumented/'manifest.json')
    must(v['sources']==s['sources']and v['compiler']==s['compiler']and s['dll']==selected['binaries'][selected['implementation']]
       and read(folder/'calls.json')['library']==sha(folder/'bin/SkulGym.dll')==v['dll'],'same application')
    arms=[conditions()[0],(build,1,'sync',options('original')),(build,1,'sync',options('both')),(build,1,'overlap',options('both'))]
    order=[0,2,1,3,3,1,2,0];items=[]
    for i,index in enumerate(order):
        b,workers,mode,extra=arms[index];label=slug(f'{key}_{i}_{index}')
        items.append(['scratch',label,'castle','38400',b,str(workers),mode,json.dumps(extra,separators=(',',':')),'512'])
    p=e/'work'/(slug(key)+'-versions.json')
    save(p,dict(versions={k:sha(d/'builds'/k/'bin/SkulGym.dll')for k,_,_,_ in arms},cases=[['castle',38400,order]],
       observer=sha(here/'sampling_trial.py'),games=sha(e/'基准/design02.json'),forecast=sha(d/'stage9b/models/forecast.json'),
       verification=sha(here/'scratch_check.py'),analysis=sha(here/'pipeline_plan.py'),creator=sha(Path(__file__)),
       selection=sha(source),journal=sha(here/'confirmation_review.py'),schedule_order=order,roles=['baseline settings','original evaluation and file append',
       'both cost interventions','both interventions plus overlap']))
    request(key,items,until,'Bounded computational cost on 38,400 actual controls or a natural end. Real emitted samples, same CPU reconstruction and optimizer, no actor feedback. One castle condition, two opposite orders. Independent on-disk replay. '+sha(p))
def audit(key,out):
    e=envroot('SKUL_EVIDENCE');meta=e/'work'/(slug(key)+'-versions.json');v=read(meta)
    must(v['creator']==sha(Path(__file__))and v['journal']==sha(here/'confirmation_review.py'),'observer')
    x=e/'核验'/slug(key);q=read(x/'totals.json');p=read(x/'scope.json');items=read(x/'updates.json')
    must(p['version']==sha(meta)and not p['output_weights_written']and q['analysis']==v['analysis'],'prior checks')
    must([r['arm']for r in items]==v['schedule_order'],'full schedule')
    totals=defaultdict(Counter);measurements={}
    for row in items:
        h=e/'实验'/slug(row['tag'])/'slot01'
        s=read(h.parent/'manifest.json');opt=s['options']
        must(s['behavior']=='frozen'and opt['case']=='castle'and opt['mode']=='learn'and row['frames']==p['series'][row['tag']]['inputs'],'sample identity')
        alerts=Counter(r['kind']+'/'+r['owner']for r in scan((h/'player.log').read_text('utf8',errors='replace').splitlines())[1])
        marks=p['series'][row['tag']];arm=row['arm'];z=totals[arm]
        meter=read(h.parent/'micro.json')
        z.update(raw=meter['raw_samples'],total_seconds=meter['total_seconds'],eligible=meter['eligible'],updates=meter['updates'],
           received=meter['frames'],active=meter['active'],runs=1)
        invoice=None
        if arm:
            info=SimpleNamespace(slot=h,recording=recording_root(h,opt['extra']),frequency=int((h/'meter-000.layout').read_text('utf-8-sig').splitlines()[1]),spec=s)
            invoice=price(info)
            must(not invoice['appraisal']['invalid'],'score or RNG disagreement')
            z.update(lines=invoice['journal']['n'],appraisals=invoice['appraisal']['counts'].get('with_contexts',0))
        measurements[row['tag']]=dict(instrument=invoice,native=alerts,pressure=marks['pressure'],max_private=marks['private_mib'])
    for index,s in totals.items():
        arm=q['arms'][str(index)]
        must(arm['inputs']==s['received']and arm['eligible']==s['eligible']and arm['updates']==s['updates'],'totals')
        s['inclusive_samples_s']=s['eligible']/s['total_seconds']
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(meta),upstream=sha(x/'totals.json'),totals=totals,details=measurements,flagged=p['not_qualified'],
      scope='One castle starting condition. Includes preparation on these real samples and final drain. No feedback, long optimization, transfer or skill comparison.'))
    print('VERIFIED',len(items),[(index,round(q['inclusive_samples_s'],1),q.get('appraisals'))for index,q in totals.items()],p['not_qualified'])
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],sys.argv[3],sys.argv[4],float(sys.argv[5]))
    else:audit(*sys.argv[1:3])
