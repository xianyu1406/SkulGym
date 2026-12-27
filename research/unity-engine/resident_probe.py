"""Co-sample the OS and runtime memory counters at real interactive boundaries.

The runtime and OS quantities may overlap. Never subtract a reserved pool
from the private reservation or automatically modify any safety budget.
"""
import struct
import statistics
import numpy as np
from engine_run import *
from build_probe import after,before

FILES=('resident_probe.py','support/ResidentTrace.cs.in')
ENVIRONMENT=('LAB_RESIDENT_TRACE',)
TARGETS=('AgentLink.cs','ResidentTrace.cs')
FIELDS=('tick','frame','room','gc','managed','used','allocated','reserved','unused','private','high','rss','peak_rss','start','end')

def deploy(name):
    import player_overlay
    player_overlay.deploy(name)
    p=envroot('SKUL_EVIDENCE')/'work'/name/'player_overlay.py'
    must(sha(p)==sha(here/p.name),'adapter source')
    s=before(p.read_text('utf8'),"    elif mode=='motor':",
       "    elif mode=='resident':\n        import resident_probe as impl\n")
    p.write_text(s,encoding='utf8',newline='\n')
    save(p.parent/'residency-source.json',dict(original=sha(here/p.name),extension=sha(p),method=sha(Path(__file__))))

def edit(src):
    s=after((src/'src/AgentLink.cs').read_text('utf8'),'ActorReceipt.Begin(instance,episodeFrame,room);',
             'ResidentTrace.Begin(episodeFrame,room);')
    end='QueryAudit.Close();ActorReceipt.Close();'
    must(s.count(end)==2,'exit')
    s=s.replace(end,'ResidentTrace.Finish(episodeFrame,room);'+end)
    return {'AgentLink.cs':s.encode('utf8'),'ResidentTrace.cs':(here/'support/ResidentTrace.cs.in').read_bytes()}
def inputs(e,tag,stage,prior,write):
    source=read(here/'residency-source.json');reference=e/'核验/resources_stage27_unload.json'
    must(source['extension']==sha(here/'player_overlay.py')and source['method']==sha(Path(__file__))and
        read(reference)['summary']['castle']['valid']>=23,'scope')
    f=e/'核验/rep_cast27f6_initial_room.json'
    must(read(f)['margin']['ram']<0,'observed shortage')
    data=dict(previous=None,load=sha(reference),review=sha(f))
    if stage=='short' and not prior:
        return [('tree',6000,'pilot'),('hero',12000,'pilot')],data
    must(stage=='rooms' and prior,'conditions')
    file=e/'核验'/(slug(prior)+'_resident.json');q=read(file)
    must(q['stage']=='short'and q['extend']and q['technical'],'calibrated')
    data['previous']=sha(file)
    return [(key,240000,'autonomous')for key in ('castle','mirror','mirror','castle')],data
def switches(s,r,e):
    if s['prior']:
        p=read(e/'核验'/(slug(s['prior'])+'_resident.json'))
        must(p['program']==s['program']and p['code']==s['methods'],'same role')
    return dict(LAB_RESIDENT_TRACE='sample')

def parse(blob,m,hz):
    n=len(m['tick']);frequency,=struct.unpack_from('<q',blob);count,=struct.unpack_from('<i',blob,len(blob)-4)
    must(frequency==hz and count>=2 and len(blob)==12+104*count,'format')
    records=[dict(zip(FIELDS,row))for row in struct.iter_unpack('<4i11q',blob[8:-4])]
    expected=[i for i in range(n)if i%120==0 or i>0 and m['room'][i]!=m['room'][i-1]]+[n]
    must([v['tick']for v in records]==expected,'adaptive coverage')
    prev=None
    for t in records:
        i=t['tick']
        if i<n:
            must(t['frame']==m['unity'][i]and t['room']==m['room'][i],'frame')
        else:
            must(t['frame']>=m['unityAfter'][-1],'close')
        must(t['private']>0 and t['high']>=t['private']and t['peak_rss']>=t['rss']>0 and
             t['end']>=t['start'] and min(t[k]for k in FIELDS[3:9])>=0,'measurements')
        if prev is not None:
            must(t['start']>=prev['end']and all(t[key]>=prev[key]for key in ('gc','high','peak_rss')),'high-water')
        prev=t
    return records

def calculate(records,hz,external):
    fields=FIELDS[3:13]
    m=2**20
    def scale(k,v):return v if k=='gc'else round(v/m,4)
    def info(t):return {k:scale(k,t[k]) for k in fields}|dict(tick=t['tick'],room=t['room'])
    def difference(t,z):return {k:scale(k,t[k]-z[k])for k in fields}
    bumps=[dict(tick=y['tick'],room=y['room'],start=x['tick'],delta=difference(y,x))
        for x,y in zip(records,records[1:])if y['high']>x['high']]
    biggest=max(t['high']for t in records)
    high=next(t for t in records if t['high']==biggest)
    before=records[0];last=records[-1]
    q=external['private']-biggest/m;w=external['working']-max(t['peak_rss']for t in records)/m
    # External samples can miss the final exit. Keep either sign visible.
    cost=[(t['end']-t['start'])*1.e6/hz for t in records]
    return dict(n=len(records),base=info(before),high=info(high),last=info(last),changes=bumps,
        maximum={k:scale(k,max(t[k]for t in records))for k in fields},
        until_high=difference(high,before),after_high=difference(last,high),
        largest=sorted(bumps,key=lambda w:-w['delta']['high'])[:5],missing=[k for k in fields[1:6]if all(t[k]==0 for t in records)],
        timestamp_us=dict(median=statistics.median(cost),total=sum(cost),peak=max(cost)),
        external=external,external_minus_internal=dict(private=q,working=w))
def measure(v,f,actor,q):
    m,h,_,_=actor
    blob=f/'resident.bin';sample=f.parent/'resources.jsonl'
    rows=[v['processes']['1']for v in map(json.loads,sample.read_bytes().splitlines()) if '1' in v['processes']]
    outside=dict(private=max(t['peak_private']for t in rows),working=max(t['peak_rss']for t in rows))
    values=parse(blob.read_bytes(),m,h);stats=calculate(values,h,outside)
    same=all(abs(t)<=32 for t in stats['external_minus_internal'].values())
    print(v['label'],stats['n'],stats['base']['private'],stats['high']['high'],stats['until_high']['managed'],
          stats['until_high']['reserved'],stats['missing'],stats['external_minus_internal'],same)
    return dict(source=sha(blob),outside=sha(sample),monitor=stats,agreement=same)

def conclude(e,q,rows):
    initial=q['stage']=='short'
    decision=initial and all(r['measurement']['aligned']and r['data']['agreement']and
        not r['data']['monitor']['missing']for r in rows)
    return dict(extend=decision,sampled=sum(t['data']['monitor']['n']for t in rows),
       scope='Counters are descriptive only. Peak increments are time-local, not object ownership or evidence that a pool can be removed. No change to admission limits.')
if __name__=='__main__':
    if sys.argv[1]=='deploy':deploy(sys.argv[2])
    else:raise SystemExit('deploy an isolated trace reader')
