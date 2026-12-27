"""Prospective analysis of dash steering feedback in independently executed bouts."""
from engine_run import *
from build_probe import after
from motor_signals import trials,tabulate,decode,by_group

FILES=('motor_trial.py','motor_signals.py','support/MotorReceipt.cs.in')
ENVIRONMENT=('LAB_MOTOR_READS',)
TARGETS=('AgentLink.cs','MotorReceipt.cs')

def edit(src):
    s=after((src/'src/AgentLink.cs').read_text('utf8'),'ActorReceipt.Sensed(s);','MotorReceipt.Observe(episodeFrame,s);')
    must(s.count('QueryAudit.Close();ActorReceipt.Close();')==2,'close points')
    s=s.replace('QueryAudit.Close();ActorReceipt.Close();','MotorReceipt.Close();QueryAudit.Close();ActorReceipt.Close();')
    return {'AgentLink.cs':s.encode('utf8'),'MotorReceipt.cs':(here/'support/MotorReceipt.cs.in').read_bytes()}

def inputs(e,tag,stage,prior,write):
    f=e/'核验/dirhold27_history.json';z=read(f)
    must(len(z['rows'])==26 and all(r['checked']for r in z['rows']),'earlier evidence')
    context=dict(anchor=sha(f),parent=None)
    if stage=='calibration'and not prior:
        tasks=[('tree',6000,'gate'),('hero',12000,'gate')]
    else:
        must(stage=='field' and prior,'trial')
        p=e/'核验'/(slug(prior)+'_motor.json');v=read(p)
        must(v['technical']and v['stage']=='calibration'and v['extend'],'control')
        context['parent']=sha(p)
        tasks=[(k,120000,group)for k,group in [('castle','explore'),('mirror','explore'),('mirror','verify'),('castle','verify')]]
    return tasks,context

def switches(s,r,e):
    if s['prior']:
        q=read(e/'核验'/(slug(s['prior'])+'_motor.json'))
        must(q['program']==s['program'] and q['code']==s['methods'],'same observations')
    return dict(LAB_MOTOR_READS='active')
def measure(v,f,actor,q):
    m,_,_,names=actor;path=f/'motor.bin';raw=decode(path.read_bytes(),m)
    windows={};primary=None
    for h in (6,3,12):
        events=list(trials(m,raw,names,h));windows[str(h)]=tabulate(events)
        if h==6:primary=events
    sub=windows['6']
    print(v['label'],v['variant'],sub['attempts'],sub['valid'],sub['matches'],flush=True)
    return dict(samples=len(raw),trace=sha(path),windows=windows,primary=primary,groups=by_group(primary))
def conclude(e,q,rows):
    result={}
    for arm in sorted({v['arm']for v in rows}):
        obs=[x for v in rows if v['arm']==arm for x in v['data']['primary']]
        result[arm]=dict(summary=tabulate(obs),groups=by_group(obs))
    return dict(cohorts=result,extend=q['stage']=='calibration'and all(
        v['measurement']['aligned'] and v['data']['windows']['6']['valid']>0 for v in rows),
        scope='Engine-provided action running, evasion, and later movement are separate outcomes. No return or independent episode estimate follows from these window counts.')
