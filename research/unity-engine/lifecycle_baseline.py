"""Does the previously observed class of native exception also occur in the old bridge?
Incident exposure only. No exception filtering, no score, no retuning of game actions.
"""
from engine_run import *
from session_health import scan
from decision_pass import prepare
from reconcile import receipt
from collections import Counter
import re
def plan(key,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    control=read(e/'基准/controller.json');source=e/'work/steady_pair25.json'
    must(time.time()<until<=time.time()+86400 and sha(d/'stage9b/bin/SkulGym.dll')==control['files']['bin/SkulGym.dll'],'original')
    rows=[]
    for index,threads in enumerate([0,1,1,0]):
        tag=slug(f'{key}_{index}')
        must(not(e/'实验'/tag).exists(),'new attempt')
        rows.append([tag,'--case','castle','--build','stock','--threads',str(threads),'--mode','auto',
                     '--batch','960','--frames','288000'])
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),
        guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),
        jobs=rows,binary=control['files']['bin/SkulGym.dll'],reference=sha(source),
        audit={k:sha(here/k)for k in ('lifecycle_baseline.py','decision_pass.py','session_health.py')},
        purpose='Frozen original autonomous bridge, default or single worker in a reversed sequence. Longer 288k maximum because the original clock spends many input ticks during transitions. Check for exceptions also occurring under the unchanged historic program and record stage coverage. Never compare unadjusted counts as independent incidence rates or evaluate wins.'))
    print('FROZEN incident survey',len(rows))

def one(e,tag):
    h=e/'实验'/slug(tag);slot=h/'slot01';x=read(h/'manifest.json');safe=read(h/'safety.json')
    must(safe['save_unchanged']and safe['no_clients']and not safe['faults']and safe['original_binaries_unchanged'],'receipt')
    must(x['options']['slots']==1 and x['options']['repeats']==1 and x['options']['mode']=='auto','one fresh launch')
    info=read(slot/'e000/result.json');log=slot/'player.log';m=read(slot/'admission.json')
    text=log.read_text(encoding='utf-8-sig',errors='replace').splitlines()
    starts,events=scan(text)
    changes=[]
    for index,line in enumerate(text):
        found=re.match(r'^\[Load Stage\]\s+(\w+),',line)
        if found:changes.append((index+1,found[1]))
    for event in events:
        preceding=[v for i,v in changes if i<=event['line']]
        event['last_scene']=preceding[-1]if preceding else None
        event['later_scene_seen']=bool(any(i>event['line']for i,v in changes))
    status=prepare(slot,check_meter=(slot/'meter-000.f64').exists())
    deep=next((i for i,room,scene,map_name in info['rooms']if scene=='Chapter3'),None)
    q=[z for z in events if z['owner'].startswith('Level.Chest.OnDiscard')]
    return dict(label=tag,program=m['dll'],workers=x['options']['threads'],unmodified=x['options']['build']=='stock',
      n=info['frames'],terminal=info['terminal'],room=info['endpoint']['room'],start=sha(slot/'start.json'),seconds=info['wall'],
      visible_chapter3=deep,visible_after_chapter3=info['frames']-deep if deep is not None else None,
      summary=Counter(z['owner']for z in events),chest=len(q),before_later_stage=sum(z['later_scene_seen']for z in q),
      locations=Counter(z['last_scene']for z in q),events=events,log=sha(log),status=status['issues'],
      new_binding=status['alignment'],pressure=sum(bool(json.loads(r)['pressure'])for r in (h/'resources.jsonl').open('rb')))
def audit(key,output):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(key)+'.json');s=read(p)
    must(all(sha(here/k)==v for k,v in s['audit'].items()),'study drift')
    data={};known=read(e/'基准/design02.json')['cases']['castle']
    for cmd in s['jobs']:
        tag=cmd[0];h=e/'实验'/slug(tag)
        r=receipt(e,key,tag);must(r['exit']==0 and read(h/'manifest.json')['case']==known,'assigned')
        record=one(e,tag)
        must(record['unmodified']and record['program']==s['binary']and record['workers']==int(cmd[cmd.index('--threads')+1]),'original treatment')
        data[tag]=record
        print(tag,record['n'],record['visible_chapter3'],record['chest'],record['before_later_stage'],record['summary'].most_common(3))
    save(e/'核验'/(slug(output)+'.json'),dict(source=sha(p),code=sha(Path(__file__)),observed=data,
       limits='Only checks presence at the program boundary. Exposure length, room choice, jitter, wall rate and device state vary. A shared error type cannot establish equal frequency, cause or effects.'))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]))
    else:audit(*sys.argv[1:3])
