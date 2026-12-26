"""Full 368-field conformance test for a single live game input source.
One local reply remains required for every packet. Model execution stays disabled.
"""
from feed_trials import *
from build_feed import stream
from build_engine_only import build
from build_probe import before,after,replace
from build_cadence import rewrite
from build_wire import write_source
import csv
def overlay(folder):
    stream(folder)
    src=folder/'src'
    def wire(s):
        s=after(s,'internal string raw, result;','\n        internal byte[] payload;')
        return after(s,'s.Write(data,0,data.Length);','\n                                if(j.payload!=null)s.Write(j.payload,0,j.payload.Length);')
    rewrite(src/'Protocol.cs',wire)
    def link(s):
        s=replace(s,'raw=raw.Substring(0,raw.Length-1)+",\\"state\\":"+JsonUtility.ToJson(snapshot)+"}";','StateWire.Emit(snapshot,active,ref raw);')
        s=before(s,'Pilot.Close();Reply();Bench.Release();quitting=true;','StateWire.Close();')
        return before(s,'if(channel!=null)channel.Close();Pilot.Close();','StateWire.Close();')
    rewrite(src/'AgentLink.cs',link)
    (src/'StateWire.cs').write_text(write_source(),encoding='utf8',newline='\n')
def identity():
    return {k:sha(here/k)for k in ('packet_wire.py','state_wire.py','state_schema.json','build_wire.py','build_feed.py')}
def create(name):
    d=envroot('SKUL_LAB');previous=d/'builds/framefeed26'
    q=read(previous/'manifest.json')
    r=build(name,overlay,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','FrameQueue.cs','Protocol.cs','StateWire.cs'),
       dict(origin=q['dll'],generator=identity()))
    actual=read(r/'manifest.json')['sources']
    must(sorted(k for k,v in actual.items()if q['sources'].get(k)!=v)==['AgentLink.cs','Protocol.cs','StateWire.cs'],'changed input or actor')
def schedule(name,phase,until,parent=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');b=d/'builds/streamwire26'
    meta=read(b/'engine-only.json');must(meta['extension']['generator']==identity(),'transport changed')
    source=read(e/'核验/feed_first26_review.json')
    must(source['eligible']and source['methods']==source_identity(),'feed')
    checks=['feed_first26_review','core_epoch26_report']
    if phase=='audit':layout=[(c,'dual',1)for c in ('tree','hero')]
    elif phase=='paired':
        a=read(e/'核验'/(slug(parent)+'.json'));checks.append(parent)
        must(a['conformant']and a['phase']=='audit'and a['bridge']==meta['program']and a['methods']==identity()and
           sum(q['dual']for q in a['samples'])==18002,'full equivalence')
        layout=[]
        for i,c in enumerate(('tree','hero')):
            for n in (1,8,60):
                entries=['text','bin','bin','text']
                if (i+n)%2:entries=entries[::-1]
                layout.extend((c,f,n)for f in entries)
    else:raise ValueError('phase')
    jobs=[]
    for c,mode,n in layout:
        r=condition(c,build='streamwire26')
        r['flags'].update(LAB_FEED='packet',LAB_WIRE=mode)
        r.update(live=True,extension=source_identity(),link=identity(),step_batch=n,phase=phase)
        jobs.append(r)
    register(name,jobs,until,'Compare full-state round trips under the same externally sent primitive actions and identical response frequency. Require source-side text and binary decisions to match on every field in audit. Do not attribute closed-loop latency to pure native game speed.',previous=checks)
def audit(tag,out):
    e,p,s,_,book=sources(tag,0)
    version=s['binaries']['streamwire26'];items=[];errors=Counter();pairs=[];totals=defaultdict(list)
    for i,r in enumerate(s['schedule']):
        k=r['label'];h=e/'实验'/k/'slot01';q=check_one(tag,i);f=book/(k+'.verified.json')
        must(q==read(f) and r['link']==identity()and q['eligible'],'control integrity')
        response=h/'decode.json';log=h/'wire.tsv';dec=read(response)
        with log.open(encoding='utf-8-sig')as file:rows=[{a:int(b)for a,b in v.items()}for v in csv.DictReader(file,delimiter='\t')]
        frames=q['stats']['inputs'];n=r['step_batch'];count=math.ceil(frames/n)+1;fmt=r['flags']['LAB_WIRE']
        must(len(rows)==count and [a['frame']for a in rows]==[*range(0,frames,n),frames]and
              all(a['frequency']>0 for a in rows)and dec['fields']==368,'wire extent')
        must(all((a['binBytes']>0)==(fmt!='text')and (a['jsonChars']>0)==(fmt!='bin')for a in rows),'wire payload')
        must(dec['binary_bytes']==sum(a['binBytes']for a in rows)and dec['samples']==(0 if fmt=='text'else count)and
             dec['dual']==(count if fmt=='dual'else 0)and dec['dual_fields']==dec['dual']*368,'match count')
        errors.update(dec['field_errors'])
        brief=dict(label=k,case=r['case'],format=fmt,batch=n,rows=count,dual=dec['dual'],values=dec['dual_fields'],
             exact=dec['direct_equality'],errors=dec['field_errors'],rate=q['measure']['active_hz'],engine=q['measure']['inside_update_hz'],
             roundtrip_gap=q['measure']['control_gap_us'],cpu=q['measure']['cpu'],host_s=q['measure']['host_s'],
             bytes=dec['binary_bytes'],characters=sum(a['jsonChars']for a in rows),
             serialize_us=1e6*sum((a['binTicks']+a['jsonTicks'])/a['frequency']for a in rows)/count,
             read_decode_s=(dec['receive_ns']+dec['decode_ns'])*1.e-9,receipt=sha(f),wire=sha(log),decoded=sha(response))
        items.append(brief);totals[(r['case'],n,fmt)].append(brief)
    contrasts=[]
    for (c,n,fmt),samples in sorted(totals.items()):
        if fmt!='text':continue
        variant=totals[c,n,'bin'];must(len(samples)==len(variant)==2,'order')
        def value(rows,k):return statistics.geometric_mean(x[k]for x in rows)
        effect={k:value(variant,k)/value(samples,k) for k in ('rate','engine','roundtrip_gap','serialize_us','cpu','host_s')}
        contrasts.append(dict(case=c,batch=n,effect=effect,base=value(samples,'rate'),new=value(variant,'rate')))
    save(e/'核验'/(slug(out)+'.json'),dict(study=sha(p),phase=s['schedule'][0]['phase'],conformant=not errors,
          bridge=version,methods=identity(),samples=items,contrasts=contrasts,errors=errors))
    print('FIELD MATCH',not errors,sum(z['values']for z in items),sum(z['exact']for z in items),dict(errors))
    for q in contrasts:print(q['case'],q['batch'],round(q['base'],2),round(q['new'],2),round(q['effect']['rate'],4))
if __name__=='__main__':
    if sys.argv[1]=='create':create(sys.argv[2])
    else:audit(*sys.argv[1:3])
