"""Lock an instrumented reference and an independent change to demand pacing."""
from engine_run import *
from cadence_panel import options

def arm(name):
    if name not in ('reference','map','required','load','load_required'):raise ValueError(name)
    base='pace'if name=='reference'else 'load'if name.startswith('load')else 'map'
    return dict(options(base),LAB_REQUEST_PACE='pace'if name in ('required','load_required')else'record')
def bind(label,build,until,kind):
    must(kind in ['pilot','instrument','comparison','load_check']and time.time()<until<=time.time()+86400,'bounded experiment')
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');slug(build);slug(label)
    ref=e/'work/cadence_complete25.json';prior=read(ref);extra=prior['panel']
    folder=d/'builds'/build;calls=folder/'calls.json';auth=read(calls)
    must(auth['library']==sha(folder/'bin/SkulGym.dll') and auth['generation']==sha(here/'build_wait_probe.py')and
         auth['base']==sha(here/'support/PendingObservation.cs.in')and auth['source']==sha(e/'核验/waitsites25.json'),'probe identity')
    must(prior['extra_design']==sha(e/'基准'/(extra+'.panel.json')),'start identity')
    table=read(e/'基准'/(extra+'.panel.json'))
    used=sorted(x['case'] for x in table['groups']if x['difficulty']>=0)
    assignments=[];jobs=[];inputs={};roles={}
    names=('reference','map','required')
    if kind=='pilot':assignments=[(extra+'_2',['map','required'])];size=1440
    elif kind=='instrument':assignments=[(extra+'_2',['reference','map','required','required','map','reference'])];size=3840
    elif kind=='comparison':
        # Keep the original finding as a separate discovery case. One forward and
        # one reversed Latin order per remaining difficulty.
        cases=[v for v in used if v!=extra+'_2'];must(len(cases)==3,'panel')
        for i,name in enumerate(cases):
            order=names[i:]+names[:i];assignments.append((name,list(order+tuple(reversed(order)))))
        size=4800
    else:
        for j,name in enumerate(used):
            order=['load','load_required']
            if j%2:order.reverse()
            assignments.append((name,order+order[::-1]))
        size=4800
    for j,(case,modes)in enumerate(assignments):
        source=prior['sources'][case]+'/slot01/sample-000/actions.bin'
        tape=e/'实验'/source
        must(tape.stat().st_size>=4*size and sha(tape)in prior['input_sha'].values(),'locked command stream')
        for i,mode in enumerate(modes):
            name=slug(f'{label}_{j}_{i}')
            must(not(e/'实验'/name).exists(),'existing result')
            row=[name,'--case',case,'--panel',extra,'--mode','full','--build',build,'--frames',str(size),'--batch','960',
                 '--threads','1','--extra',json.dumps(arm(mode),separators=(',',':')),'--tape','@runs/'+source]
            jobs.append(row);inputs[name]=sha(tape);roles[name]=mode
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
       versions={build:auth['library']},design=prior['design'],panel=extra,extra_design=prior['extra_design'],origin=sha(ref),
       jobs=jobs,roles=roles,input_sha=inputs,kind=kind,calls=sha(calls),assignments=assignments,
       audit={k:sha(here/k) for k in ['async_wait_plan.py','async_wait_review.py','build_wait_probe.py','support/PendingObservation.cs.in']},
       purpose='Identical press sequence. Compare resolved input, actual equipped first skull, event binding, reached room 3 and enemy exposure. Observe completion reads in native iterators without altering results. Pace only the next update after a false read, unless a normal wait covers it. No promotion or player tuning. Retain censored, missed and pressure cases.')
    save(e/'work'/(label+'.json'),spec)
    print('FROZEN',label,len(jobs),size,build,kind)
if __name__=='__main__':bind(sys.argv[1],sys.argv[2],float(sys.argv[3]),sys.argv[4])
