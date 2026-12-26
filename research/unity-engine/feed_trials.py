"""Compare fixed inputs delivered before launch with bounded action packets sent at runtime.
All treatments are engine-only. No input is repeated or interpolated by this module.
"""
from engine_bench import *
from tape_packet import pack,account
import engine_run
import numpy as np

class SendInputs:
    def __init__(self,wire,case_data):
        self.wire=wire;self.source=case_data;self.next=0;self.calls=0;self.pack_s=0.;self.unused=0
    def __getattr__(self,name):return getattr(self.wire,name)
    def call(self,op,**kw):
        if op!='auto':return self.wire.call(op,**kw)
        must(set(kw)=={'frames'}and not self.unused,'unauthorized or finished input request')
        a=self.next;b=a+kw['frames']
        must(0<=a<b<=len(self.source),'no fabricated suffix')
        start=time.perf_counter()
        fields=pack(self.source[a:b],a)
        self.pack_s+=time.perf_counter()-start
        rep=self.wire.call(op,**fields)
        used=rep['state']['frame']-a
        must(0<used<=kw['frames'],'response progress')
        self.next+=used;self.calls+=1;self.unused=kw['frames']-used
        return rep
def source_identity():
    return {k:sha(here/k)for k in ('feed_trials.py','tape_packet.py','build_feed.py','support/FrameQueue.cs.in')}
def register_feed(tag,phase,until,preceding=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    spec=read(d/'builds/framefeed26/engine-only.json')
    must(spec['extension']['source']==sha(here/'support/FrameQueue.cs.in')and spec['extension']['code']==sha(here/'build_feed.py'),'actor')
    steps=[];previous=['raw_worker26_closed','core_epoch26_report']
    if phase=='pilot':
        cells=[('tree',960,True),('tree',960,False)]
    elif phase=='compare':
        parent=read(e/'核验'/(slug(preceding)+'.json'))
        must(parent['phase']=='pilot'and parent['eligible']and parent['methods']==source_identity(),'pilot first')
        previous.append(preceding)
        cells=[]
        for case in ('tree','hero'):
            one=[(case,960,False),(case,960,True),(case,60,True),(case,8,True),(case,1,True)]
            if case=='hero':one.reverse()
            cells+=one+one[::-1]
    else:raise ValueError('treatment')
    for case,batch,live in cells:
        z=condition(case,build='framefeed26')
        if live:z['flags']['LAB_FEED']='packet'
        z.update(step_batch=batch,live=live,phase=phase,extension=source_identity())
        steps.append(z)
    register(tag,steps,until,'Physical input issue at runtime vs loaded tape. Each packet supplies one mask per real engine tick. No player decisions. Include loopback response cost separately from active engine time and end-to-end sampling frequency.',previous=previous)
def inner(tag,i):
    e,p,s,r,book=sources(tag,i);vacancy(s,r)
    k=r['label'];entry=book/(k+'.entry.json');pre=read(entry)
    must(pre['permitted']and pre['hash']==sha(p)and pre['index']==i and source_identity()==r['extension'],'guard')
    o=command(s,r);o.batch=r['step_batch'];validate_options(o)
    must(o.slots==1 and o.mode=='engine'and o.extra.get('LAB_FEED')==('packet'if r['live']else None)and o.batch in (1,8,60,960),'profile')
    raw=Path(o.tape).read_bytes()
    actions=struct.unpack('<%di'%(len(raw)//4),raw)
    cmd=vars(o).copy();cmd['tape']=dict(sha=sha(Path(o.tape)),bytes=len(raw))
    h=Pool(k,1,budget_for(s,r));h.until=s['until'];h.disk_forecast=pre['disk'];h.extra=pre['supplement']
    try:
        save(h.out/'manifest.json',dict(start=stamp(),options=cmd,case=h.spec['cases'][r['case']],driver=sha(here/'engine_run.py'),
             protocol=sha(p),wrapper=sha(Path(__file__)),intake=sha(entry)))
        h.open();must(pre['page']==h.base_page,'page')
        slot=h.out/'slot01';slot.mkdir();save(slot/'start.json',h.spec['cases'][o.case]['wallet'])
        game=Game(h,1,slot,o);begin=time.perf_counter();feed=None
        try:
            game.launch()
            if r['live']:
                feed=SendInputs(game.conn,actions);game.conn=feed
            run=episode(game,slot,0)
        except BaseException as ex:
            h.halt('episode '+type(ex).__name__)
            save(slot/'failure.json',dict(kind=type(ex).__name__,message=str(ex)[:480]))
            raise
        finally:closed=game.close()
        must(closed['code']==0 and not closed['error']and not closed['forced'],'exit')
        if feed:must(feed.calls==run['steps']and feed.next==run['frames'],'whole stream delivery')
        counter=None if not feed else dict(next=feed.next,commands=feed.calls,unused=feed.unused,packing=feed.pack_s)
        receipt=dict(slot=1,records=[run],wall=time.perf_counter()-begin)
        secs=run['monotone_end']-run['monotone_begin'];n=run['frames']
        save(h.out/'timing.json',dict(records=[receipt],frames=n,interval=secs,rate=n/secs,realtime=n/60/secs,streaming=counter,at=stamp()))
    finally:h.close()
    must(not h.halted.is_set(),'stopped')
def check_one(tag,i):
    e,p,s,r,book=sources(tag,i);k=r['label'];h=e/'实验'/k;folder=h/'slot01'
    rec=read(book/(k+'.json'));m=read(h/'manifest.json');z=read(h/'timing.json');n=z['frames'];pre=read(book/(k+'.entry.json'))
    must(rec['code']==0 and len(rec['hashes'])==4 and all(sha(h/q)==v for q,v in rec['hashes'].items())and
       pre['hash']==m['protocol']==rec['plan']==sha(p)and m['wrapper']==sha(Path(__file__))and pre['permitted']and
       pre['index']==i and r['extension']==source_identity()and len(pre['observations'])>=2 and
       all(x['ok']for x in pre['observations'][-2:]),'chain')
    opts=m['options'];source=tape(s,r)
    must(opts['tape']['sha']==sha(source)==s['tapes'][r['case']]['tape']and opts['extra']==r['flags']and
        opts['batch']==r['step_batch']and m['case']==read(e/'基准/design02.json')['cases'][r['case']]and
        opts['build']==r['build']and opts['threads']==1 and opts['repeats']==opts['slots']==1,'manifest')
    stats,frames=inspect_one(h,source,s['binaries'][r['build']],1,r['frames'])
    t=frames[0];data=folder/'packet-counts.bin';doc=None
    if r['live']:
        doc=account(data.read_bytes(),n)
        must(doc['used']==z['streaming']['next']and doc['packets']==z['streaming']['commands']==t.end['steps']and
             doc['unused']==z['streaming']['unused']and doc['packets']==math.ceil(n/r['step_batch']),'packets')
        sizes=doc.pop('sizes')
        must(all(v==r['step_batch']for v in sizes[:-1])and 0<sizes[-1]<=r['step_batch'],'lengths')
        doc.update(ledger=sha(data),pack_s=z['streaming']['packing'])
    else:must(not data.exists()and z['streaming']is None,'loaded reference')
    ref0='raw_worker26_05_tree'if r['case']=='tree'else'raw_worker26_00_hero'
    ref=Trace(h.parent/ref0/'slot01');match=projection(ref,t)
    timing=t.facts()['timing']
    measures=dict(active_hz=stats['rate'],inside_update_hz=1.e6/timing['total']['mean'],control_gap_us=timing['between']['mean'],
           replies=t.end['steps'],host_s=t.end['host_cpu_total'],seconds=stats['active'],cpu=t.end['process_cpu'],private=stats['peak'])
    ok=match['equivalent']and stats['finished']and not stats['alarms']and not stats['page_growth']
    return dict(tag=k,case=r['case'],enabled=r['live'],batch=r['step_batch'],measure=measures,stats=stats,packets=doc,matched=match,eligible=ok)
def run(tag):
    e,p,s,_,book=sources(tag,0);book.mkdir()
    for i,r in enumerate(s['schedule']):
        k=r['label'];z=screen(s,r);save(book/(k+'.entry.json'),dict(z,hash=sha(p),index=i))
        if not z['permitted']:print('HELD',i,k,flush=True);return
        print('START',i,k,stamp(),flush=True)
        start=time.perf_counter()
        proc=subprocess.run([sys.executable,'-B','-u',str(Path(__file__)),'worker',tag,str(i)],capture_output=True,cwd=here,
             env={a:b for a,b in os.environ.items()if a not in ENV_KEYS},creationflags=subprocess.CREATE_NO_WINDOW)
        h=e/'实验'/k;(book/(k+'.out')).write_bytes(proc.stdout+proc.stderr)
        save(book/(k+'.json'),dict(code=proc.returncode,plan=sha(p),at=stamp(),wall=time.perf_counter()-start,
             hashes={f:sha(h/f)for f in ('safety.json','timing.json','manifest.json','preflight.json')if(h/f).exists()}))
        if proc.returncode:print('INCOMPLETE',k,(proc.stdout+proc.stderr)[-400:].decode(errors='replace'));return
        q=check_one(tag,i);save(book/(k+'.verified.json'),q)
        print('PASS',i,k,q['eligible'],r['step_batch'],q['stats']['inputs'],round(q['measure']['active_hz'],2),flush=True)
        if not q['eligible']:print('WITHHELD',k,flush=True);return
    print('PASS COMPLETE',tag,len(s['schedule']),stamp())
def close(tag,out):
    e,p,s,_,book=sources(tag,0);runs=[];classes=defaultdict(list);pairs=[]
    for i,r in enumerate(s['schedule']):
        v=check_one(tag,i)
        must(read(book/(r['label']+'.verified.json'))==json.loads(json.dumps(v)),'verifier')
        runs.append(v)
        k=v['case']+'/'+(str(v['batch'])if v['enabled']else'preloaded')
        classes[k].append(v['measure'])
    for a,b in combinations(runs,2):
        if a['case']==b['case']:
            q=projection(*(Trace(e/'实验'/r['tag']/'slot01')for r in (a,b)))
            pairs.append(q['equivalent'])
    result={k:{field:statistics.fmean(q[field]for q in group)for field in group[0]}for k,group in classes.items()}
    ok=all(pairs)and all(v['eligible']for v in runs)
    save(e/'核验'/(slug(out)+'.json'),dict(phase=s['schedule'][0]['phase'],methods=source_identity(),study=sha(p),
         pairs=len(pairs),eligible=ok,rows=runs,averages=result))
    print('EVIDENCE',len(runs),len(pairs),ok)
    for k,v in sorted(result.items()):print(k,round(v['active_hz'],2),round(v['inside_update_hz'],2),round(v['control_gap_us'],2),round(v['replies'],1))
if __name__=='__main__':
    if sys.argv[1]=='worker':inner(sys.argv[2],int(sys.argv[3]))
    elif sys.argv[1]=='check':close(*sys.argv[2:4])
    else:run(sys.argv[1])
