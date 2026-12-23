"""Retain admitted and refused launches. This cannot turn a refused experiment into a pass."""
from engine_run import *
from service_review import service
from resource_pairs import simultaneous
from reconcile import receipt

def proof(d):
    pre=read(d/'preflight.json');g=Guard(**pre['guard']);s=read(d/'safety.json')
    must(sha(d/'resources.jsonl')==s['resources']and s['save_unchanged']and s['original_binaries_unchanged']and s['no_clients'],'closure')
    config=pre['facts'];decisions=[];protected=0;denials=[];running=0;gaps=[]
    records=[json.loads(t)for t in (d/'resources.jsonl').read_bytes().splitlines()]
    for x in records:
        peers=[p['private']for p in x['processes'].values()]
        actual=g.reasons(x,(),False,config['page_total'])
        if any(v>g.ceiling for v in peers):actual.append('private')
        if actual:protected+=1
        if x['pressure']:running+=1
        projected=x['available']-sum(max(0,g.instance-y)for y in peers)-max(g.commit,math.ceil(.09*x['limit']))
        gaps.append(projected)
    for p in sorted([*d.glob('slot*/admission.json'),*d.glob('denied-*.json')]):
        v=read(p);r=v['sample'];peers=v['peers']
        reserve=max(g.commit,math.ceil(.09*r['limit']))+g.instance+sum(max(0,g.instance-m)for m in peers)
        a=g.reasons(r,peers,True,config['page_total'])
        must(sorted(a)==sorted(v.get('why',[])),'admission disagreement')
        item=dict(slot=v['slot'],grant=not a,commit=r['available'],requirement=reserve,difference=r['available']-reserve,
             reasons=a,receipts=sha(p))
        decisions.append(item)
        if a:denials.append(item)
    if denials:
        must(not any(d.glob('slot*/e*/entry.json'))and not any(d.glob('slot*/meter-*.f64')),'controlled refusal')
    return dict(admission=decisions,declined=denials,closed=s['no_clients'],faults=s['faults'],admitted=s['admissions'],
            actual_pressure=protected,forecast_pressure=running,minimum_commit=min(r['available']for r in records),
            minimum_excess_with_reservations=min(gaps),observations=len(records),resource_ledger=sha(d/'resources.jsonl'))

def diagnostic(label,output):
    e=envroot('SKUL_EVIDENCE');path=e/'work'/(slug(label)+'.json');jobs=read(path)['jobs']
    results={};raw=[];views={};cases=[]
    for cmd in jobs:
        name=cmd[0];d=e/'实验'/name
        if not d.exists():
            results[name]=dict(status='not_started');continue
        report=proof(d);index=receipt(e,label,name)
        cases.append(cmd)
        if index['exit']==0:
            s,ep=service(d)
            must(s['callback_count']==s['controlled_inputs']and all(v['commands_equal']for v in ep),'commands')
            if s['slots']>1:views[name]=simultaneous(d/'resources.jsonl')
            report.update(status='measured',service=s)
            raw.append(s)
        else:report.update(status='interrupted')
        print(name,report['status'],report['admitted'],report['forecast_pressure'],report['actual_pressure'],
              round(report['minimum_excess_with_reservations'],1),[(b['slot'],b['difference'])for b in report['admission']])
        results[name]=report
    out=e/'核验'/slug(output);out.mkdir()
    save(out/'admissions.json',dict(rows=results,resident=views,study=sha(path),code=sha(Path(__file__)),
        note='Historical launch diagnostic only. The originally required rollout balance and full allocation margin must be checked separately.'))
    save(out/'services.json',raw)
    print('ACCOUNTED',len(results),'started',len(cases),'measured',len(raw))
if __name__=='__main__':diagnostic(*sys.argv[1:3])
