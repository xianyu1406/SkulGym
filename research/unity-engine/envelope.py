"""One additional admission class: measured, finite, fixed replay only.

No change to the full-game default. Restrict both the workload and the per-child
exit boundary, increase the global floors, and reject busy or unsteady hosts.
A measured budget is valid for only its signed local inputs, not general play.
"""
from __future__ import annotations
import math,dataclasses,json,hashlib,time
from pathlib import Path
from resources import Guard
from capacity import survey

def require(flag,reason):
    if not flag:raise ValueError(reason)
def load(p):return json.loads(p.read_bytes())
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def limit(peak):
    require(math.isfinite(peak)and peak>0,'peak bound')
    std=Guard()
    # A full 50% above the measured worst private commitment, plus
    # 256 MiB per client, rounded UP. No matching of this number to free RAM.
    budget=max(1408,math.ceil((1.5*peak+256)/128)*128)
    require(budget<std.instance,'no smaller certified class')
    return dataclasses.replace(std,instance=budget,ceiling=budget-128,commit=std.commit+256,
        ram=std.ram+512,sys_disk=std.sys_disk+2048,growth_mib_min=25.)

def description(opt):
    cfg=dict(opt.extra)
    require(opt.mode=='full' and opt.threads==1 and 1<=opt.frames<=7200 and 1<=opt.repeats<=6,'short input envelope')
    require(opt.slots in (1,2)and not opt.emit and opt.batch<=960,'bounded consumers')
    require(cfg.get('LAB_WARM')=='1'and cfg.get('LAB_CALLBACKS')=='1'and cfg.get('LAB_RANDOM')=='1','telemetry and separate outputs')
    require(cfg.pop('LAB_REPLICA','shared')in ('shared','distinct'),'backing')
    require(not any(k in cfg for k in ('LAB_JSON','LAB_ASSETS','LAB_REPLAY_DELAY','LAB_PROFILER','LAB_EVENTS','PILOT_FIT_OBSERVE')),'unqualified sensors')
    return dict(build=opt.build,case=opt.case,mode=opt.mode,frames=opt.frames,repeats=opt.repeats,threads=opt.threads,
        batch=opt.batch,extra=cfg,tape=digest(Path(opt.tape)))
def controlled_sample(s):
    values=[t['facts']for t in s['readings']]
    require(len(values)>=8 and s['ceiling']>=2,'measured capacity')
    require(max(q['available']for q in values)-min(q['available']for q in values)<=384,'changing commit')
    require(max(q['cpu']for q in values)<55,'foreground activity')
    require(max(q['page_total']for q in values)==min(q['page_total']for q in values),'page file changed')

def bound_for_receipt(e,req):
    # All matching clean single-process trials contribute to the observed maximum.
    registered=load(e/'基准/design02.json')['cases'][req['case']]
    ref=load(e/'基准/controller.json')['identity']
    items=[];long=0;equal=0;peak=0.
    for p in sorted((e/'实验').glob('*/manifest.json')):
        d=p.parent
        m=load(p);o=m.get('options')or {}
        if o.get('mode')!='full'or o.get('slots')!=1 or o.get('case')!=req['case']or not o.get('tape'):continue
        if (o['tape'].get('sha')!=req['tape']or m.get('case')!=registered):continue
        if not(d/'safety.json').exists():continue
        safe=load(d/'safety.json')
        require(safe['no_clients']and safe['save_unchanged']and safe['original_binaries_unchanged'],'unresolved safety')
        require(not safe['faults'],'pressure in matching single-session history')
        if not(d/'timing.json').is_file():continue
        raw=d/'resources.jsonl'
        require(safe['resources']==digest(raw),'changed history')
        pre=load(d/'preflight.json')
        require(pre['baseline']==ref,'agent version')
        hits=load(d/'timing.json')['records'][0]['records']
        high=max(max((max([x['peak_private']for x in json.loads(line)['processes'].values()]or[0]))for line in raw.open('rb')),
                 max(h['end_memory']['peak_private']for h in hits))
        peak=max(peak,high)
        complete=min(h['frames']for h in hits)>=req['frames']
        long+=int(complete)
        similar=False
        if o.get('build')==req['build'] and o.get('threads')==req['threads'] and o.get('extra',{}).get('LAB_WARM')=='1':
            cfg=dict(o['extra']);cfg.pop('LAB_REPLICA',None)
            similar=bool(complete and o['repeats']>=req['repeats']and cfg==req['extra']and o['batch']==req['batch']and
                         pre['guard']['instance']>=Guard().instance)
            if similar:
                from service_review import service
                report,logs=service(d)
                require(report['callback_count']==report['controlled_inputs']and all(x['terminal']=='budget'for x in logs),'incomplete certification')
                require(not any(v for k,v in report['sentinels'].items()if k.endswith('faults')),'search mismatch')
                equal+=1
        items.append(dict(tag=d.name,maximum=high,eligible=complete,exact=similar,history=sha_pair(p,d/'safety.json')))
    require(long>=12 and equal>=2,'need at least twelve comparable starts and two same-or-longer exact single-client trials')
    return dict(cases=items,complete=long,matched=equal,peak=peak,bounds=dataclasses.asdict(limit(peak)))

def sha_pair(a,b):
    return [digest(a),digest(b)]
def certify(d,e,name,single):
    from types import SimpleNamespace
    from engine_run import save,stamp,slug
    home=e/'实验'/slug(single)
    options=dict(load(home/'manifest.json')['options'])
    require(options['slots']==1,'single-client qualification')
    client=load(home/'slot01/admission.json')
    script=next((x for x in sorted((e/'实验').glob('*/slot01/actions.bin'))if x.stat().st_size==options['tape']['bytes']and digest(x)==options['tape']['sha']),None)
    require(script is not None,'original recording')
    options['tape']=str(script)
    req=description(SimpleNamespace(**options));info=bound_for_receipt(e,req)
    cfg=Guard(**info['bounds'])
    cert=dict(prepared=stamp(),request=req,measure=info,source=digest(Path(__file__)),dll=client['dll'],
           registry=digest(e/'基准/design02.json'),original=dataclasses.asdict(Guard()))
    path=e/'核验'/(slug(name)+'.envelope.json');save(path,cert)
    print('QUALIFIED',req['case'],info['complete'],info['matched'],info['peak'],cfg.instance,cfg.ceiling,cfg.commit)
def checked(d,e,opt,sample=True):
    from engine_run import slug
    require(opt.slots==2,'matched pair only')
    file=e/'核验'/(slug(opt.envelope)+'.envelope.json')
    v=load(file);req=description(opt)
    require(v['source']==digest(Path(__file__))and v['registry']==digest(e/'基准/design02.json'),'certificate version')
    require(v['request']==req and v['dll']==digest(d/'builds'/slug(opt.build)/'bin/SkulGym.dll'),'different envelope')
    proof=bound_for_receipt(e,req)
    require(proof['peak']<=v['measure']['peak']and proof['complete']>=v['measure']['complete']and
            proof['matched']>=v['measure']['matched'],'new evidence requires recertification')
    certified=limit(v['measure']['peak'])
    require(dataclasses.asdict(certified)==v['measure']['bounds'],'budget calibration')
    if sample:controlled_sample(survey(d,e,10,.4,certified))
    return certified
if __name__=='__main__':
    from engine_run import envroot
    import sys
    certify(envroot('SKUL_LAB'),envroot('SKUL_EVIDENCE'),*sys.argv[1:3])
