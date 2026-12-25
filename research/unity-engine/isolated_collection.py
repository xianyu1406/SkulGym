"""Finite single-lane caller that does not reuse interrupted game state across segments."""
from __future__ import annotations
from engine_run import envroot,run,slug,must,read,save,sha,stamp,Path,validate_options
from collections import Counter
from copy import deepcopy
import json,time

def plan_path(tag):
    return envroot('SKUL_EVIDENCE')/'work'/('isolated_'+slug(tag)+'.json')

def children(opt):
    must(opt.mode=='auto'and opt.slots==1 and 1<opt.repeats<=40 and opt.tape is None,'research sessions only')
    for i in range(opt.repeats):
        z=deepcopy(opt);z.label=slug(f'{opt.label}_s{i:02d}');z.repeats=1
        validate_options(z)
        yield z

def grouped(tag,reader):
    path=plan_path(tag);root=envroot('SKUL_EVIDENCE')/'实验'
    if not path.is_file():return reader(tag)
    must(not(root/slug(tag)).exists(),'ambiguous label')
    spec=read(path);tasks=spec['children']
    must(1<len(tasks)<=40 and spec['key']==tag and tasks==[slug(f'{tag}_s{i:02d}')for i in range(len(tasks))],'invalid segments')
    rows=[];glitches=[];durations=[];warnings=Counter()
    for t in tasks:
        note=path.parent/(t+'.receipt.json');home=root/t
        if not note.is_file():
            glitches.append([t,'not verified'if home.exists()else'not started'])
            continue
        m=read(note)
        must(m['study']==sha(path)and sha(home/'safety.json')==m['safety']and sha(home/'timing.json')==m['timing'],'evidence changed')
        v=reader(t)
        must(v['tag']==t and len(v['episodes'])==1 and not v['formal_training_allowed'],'segment')
        if v['sampling_issues']:glitches.append([t,v['sampling_issues']])
        rows.append(v);durations.append(m['seconds']);warnings.update(v['native_warnings'])
    total=sum(q['input_count']for q in rows);wall=sum(durations)
    return dict(tag=tag,boundary='fresh',segments_planned=len(tasks),verified_segments=len(rows),
        input_count=total,outer_seconds_including_audit=wall,outer_inputs_per_second=total/wall if wall else None,
        formal_training_allowed=False,sampling_issues=glitches,native_warnings=warnings,sessions=rows)

def collect(opt,reader):
    jobs=list(children(opt));p=plan_path(opt.label);root=envroot('SKUL_EVIDENCE')/'实验'
    p.parent.mkdir(exist_ok=True)
    must(not p.exists()and not(root/opt.label).exists(),'existing series')
    for v in jobs:
        must(not(root/v.label).exists()and not(p.parent/(v.label+'.receipt.json')).exists()and not plan_path(v.label).exists(),'existing child')
    save(p,dict(key=opt.label,issued=stamp(),code=sha(Path(__file__)),children=[x.label for x in jobs],options=vars(opt)))
    for x in jobs:
        start=time.perf_counter();run(x);z=reader(x.label);h=root/x.label
        save(p.parent/(x.label+'.receipt.json'),dict(seconds=time.perf_counter()-start,finished=stamp(),
             study=sha(p),safety=sha(h/'safety.json'),timing=sha(h/'timing.json'),review=z['sampling_issues']))
        if z['sampling_issues']:break
    out=grouped(opt.label,reader)
    print(json.dumps(out,ensure_ascii=False,allow_nan=False,indent=2))
    must(not out['sampling_issues'],'review partial results before continuing')
    return out
