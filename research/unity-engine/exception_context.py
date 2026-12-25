"""Retain primary classifications and append lifecycle evidence from raw Unity logs.
Reject a rescan that silently loses initial records or rescopes a different file.
"""
from engine_run import *
from session_health import scan,stack
import re
from collections import Counter
STAGE=re.compile(r'^\[Load Stage\]\s+(\w+),')
def classify(lines,events):
    marks=[(i+1,m.group(1))for i,line in enumerate(lines)if (m:=STAGE.match(line))]
    records=[]
    for item in events:
        i=item['line'];at=[p for p in marks if p[0]<i];after=[p for p in marks if p[0]>i]
        old=item['owner'];current=old;metadata=0
        if old=='unknown' and i<len(lines)and lines[i].startswith('Parameter name: '):
            metadata=1
            tops=stack(lines,i)
            current=next((k for k in tops if not k.startswith(('Mono.','System.','UnityEngine.'))),old)
        records.append(dict(line=i,kind=item['kind'],original=old,observed_owner=current,skipped_header=metadata,
            scene=at[-1][1]if at else 'unassigned',next_stage=after[0]if after else None,
            follows_item_destruction='Characters.Gear.Items.Item.OnDestroy'in item['top']))
    return records
def analyse(h,expected,events):
    f=h/'player.log';must(sha(f)==expected,'different log')
    lines=f.read_text('utf-8-sig',errors='replace').splitlines()
    _,detected=scan(lines)
    must([(v['line'],v['owner'],v['kind'])for v in detected]==[(v['line'],v['owner'],v['kind'])for v in events],'coverage')
    records=classify(lines,detected)
    q=[v for v in records if v['observed_owner']=='Level.Chest.OnDiscard']
    return dict(source=expected,client=h.parent.name,slot=h.name,events=records,count=len(q),
       chapter3_seen=any(m.group(1)=='Chapter3'for line in lines if (m:=STAGE.match(line))),
       next_stage=sum(x['next_stage']is not None for x in q),item_destruction=sum(x['follows_item_destruction']for x in q),
       scenes=Counter(r['scene']for r in q),all_types=Counter(r['observed_owner']for r in records))
def summarise(rows):
    scenes=Counter();owners=Counter()
    for r in rows:scenes.update(r['scenes']);owners.update(r['all_types'])
    return dict(clients=len(rows),containing=sum(bool(t['count'])for t in rows),next_stage_logs=sum(bool(t['next_stage'])for t in rows),
        visible_ch3=sum(t['chapter3_seen']for t in rows),chest=sum(t['count']for t in rows),with_later_stage=sum(t['next_stage']for t in rows),
        item_destruction=sum(t['item_destruction']for t in rows),scenes=scenes,all_observed_owners=owners)
def review(key,out,stock=None):
    e=envroot('SKUL_EVIDENCE');src=e/'核验'/slug(key)/'rotations.json';proof=[sha(src)];groups={'candidate':[]}
    for v in read(src)['series']:
        for i,h in enumerate(v['logs'],1):
            groups['candidate'].append(analyse(e/'实验'/v['label']/('slot%02d'%i),h['version'],h['events']))
    if stock:
        ref=e/'核验'/(slug(stock)+'.json');proof.append(sha(ref))
        for name,item in read(ref)['observed'].items():
            must(item['unmodified'],'frozen control')
            groups.setdefault('stock_'+str(item['workers']),[]).append(analyse(e/'实验'/slug(name)/'slot01',item['log'],item['events']))
    data={k:summarise(g)for k,g in groups.items()}
    save(e/'核验'/(slug(out)+'.json'),dict(inputs=proof,code=sha(Path(__file__)),episodes=groups,overview=data,
       scope='A stage line after a stack establishes that the exception was logged before another load. Missing a later stage does not prove shutdown, scene membership at throw, or a stall. No assumptions about causation, external reports, loot or equal exposure.'))
    for k,r in data.items():print(k,r)
if __name__=='__main__':review(*sys.argv[1:4])
