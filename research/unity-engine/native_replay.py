"""Run per-tick fixed controls on an in-run checkpoint from the blank-slot study.
This is a high-observation protocol. Its wall cost includes a full RPC per tick.
"""
from native_point import *
import gzip,itertools
from prefix_gate import IDMap,check_pair

def one_run(tag,source,tape_source,n):
    must(1<=n<=7200,'native replay budget')
    root=envroot('SKUL_EVIDENCE')/'实验'
    file,base=allowed_point(root,source)
    witness=root/slug(tape_source)
    proof=read(witness/'checkpoint.json');ok=read(witness/'safety.json')
    must(proof['input']==source and proof['initial']['continued']and proof['frames']>=n,'checkpoint relation')
    must(ok['no_clients']and ok['save_unchanged']and ok['original_binaries_unchanged']and not ok['faults'],'script isolation')
    tape=witness/'slot01/actions.bin';commands=replay_mask(tape,n)
    h=Controller(slug(tag));g=None
    try:
        p=h.out/'slot01';p.mkdir()
        now=time.perf_counter;start=now();area=stage(p,file);copied=now()-start
        opt=argparse.Namespace(mode='step',build='stock',threads=1,case='castle',slots=1,frames=n,repeats=1,tape=None,extra={})
        save(h.out/'manifest.json',dict(options=vars(opt),started=stamp(),kind='native command replay',input=source,input_hash=sha(file),
            tape_source=tape_source,tape=sha(tape),driver=sha(here/'engine_run.py'),code=sha(Path(__file__))))
        h.open();begin=now();g=Native(h,1,p,opt);g.launch()
        must(g.current['isolated']and g.binary==h.ctrl['files']['bin/SkulGym.dll'],'version')
        at=now();v=g.conn.call('inspect')['campaign'];seen=now()
        must(len(v)==39 and v==proof['initial']and view_delta(base['exported'],v)==['kind']and v['kind']=='copy','native view')
        save(p/'before.json',v)
        h.protect();r0=now();s=g.conn.call('resume')['state'];r1=now()
        save(p/'entry.json',s)
        ref=read(witness/'slot01/entry.json')
        fields='chapter map seed difficulty traits tech hp maxHp items gold bones darkQuartz skull nextSkull kills bossKills'.split()
        distinct=[field for field in fields if s.get(field)!=ref.get(field)]
        save(p/'opening.json',dict(fields=fields,differences=distinct))
        must(not distinct and s['frame']==0 and not s['rookie'],'start state '+str(distinct))
        opening=s['unityFrame'];refresh=now();bound=0
        start_script=now()
        with gzip.open(p/'timeline.jsonl.gz','xb',compresslevel=1)as out:
            out.write(json.dumps(s,ensure_ascii=False,separators=(',',':')).encode()+b'\n')
            for i,mask in enumerate(commands):
                if now()-refresh>=.1:
                    h.protect();refresh=now();h.phase[1]='readback/'+str(i)
                s=g.conn.call('step',frames=1,mask=mask)['state']
                must(len(s)==368 and s['frame']==i+1 and s['unityFrame']==opening+i+1 and s['bindFrame']==opening+i,'tick')
                must(s['held']==mask and s['sampled']==262143 and not s.get('sensorError')and not s['rookie'],'delivery')
                bound+=1
                out.write(json.dumps(s,ensure_ascii=False,separators=(',',':')).encode()+b'\n')
                if s['outcome']or s['stop']:break
        elapsed=now()-start_script
        save(p/'latest.json',s)
        result=g.close();g=None
        must(not result['forced']and not result['error']and result['code']==0,'clean shutdown')
        must(sha(file)==sha(area/'source.dat')==base['sha'],'preserved input')
        save(h.out/'checkpoint.json',dict(family='native_replay_v1',input=source,at=stamp(),frames=bound,seconds=elapsed,staging=copied,
             read=seen-at,resume=r1-r0,from_launch=r1-begin,input_identity=base['sha'],timeline=sha(p/'timeline.jsonl.gz'),
             terminal=s['outcome']or ('stop'if s['stop']else'budget'),endpoint={k:s[k]for k in fields}))
        print('PASS native commands',tag,bound,round(bound/elapsed,1))
    except BaseException as exc:
        save(h.out/'failure.json',dict(note=str(exc)[:400],trace=traceback.format_exc()[-1050:]));raise
    finally:
        try:
            if g:g.close()
        finally:h.close()
def check(tag,names):
    root=envroot('SKUL_EVIDENCE')/'实验';panels={}
    for key in names:
        d=root/slug(key);record=read(d/'checkpoint.json');src=read(d/'manifest.json')
        p=d/'slot01/timeline.jsonl.gz'
        must(record['timeline']==sha(p)and read(d/'safety.json')['save_unchanged'],'audit')
        panels[key]=(p,record,src)
    values=[]
    for (i,(x,u,s)),(j,(y,v,t))in itertools.combinations(panels.items(),2):
        must(s['tape']==t['tape']and s['input_hash']==t['input_hash'],'controlled pair')
        mapper=IDMap();raw=Counter();diff=Counter();first={};flags={}
        with gzip.open(x,'rb')as a,gzip.open(y,'rb')as b:
            for n,(l,r)in enumerate(zip(a,b)):
                left,right=json.loads(l),json.loads(r)
                must(left['frame']==right['frame']==n and left['held']==right['held'],'script')
                if not n:start0=left['unityFrame'];start1=right['unityFrame']
                w,z=check_pair(left,right,mapper,start0,start1);raw.update(w);diff.update(z)
                if z and not first:first=dict(tick=n,fields=sorted(z))
                for col in ['enemies','enemyMotionClips','hp','kills','damage','taken','gold','skull','items','map','x','y']:
                    if col in z:flags.setdefault(col,n)
        must(n==min(u['frames'],v['frames']),'extent')
        values.append(dict(left=i,right=j,common=n,raw=raw,mapped=diff,first=first,first_fields=flags,agreed=not diff,
            final_mismatch=view_delta(u['endpoint'],v['endpoint'])))
        print('PASS',i,j,n,first,flags)
    save(root.parent/'核验'/(slug(tag)+'.json'),dict(values=values,records={k:v[1]for k,v in panels.items()},at=stamp()))
if __name__=='__main__':
    if sys.argv[1]=='review':check(sys.argv[2],sys.argv[3:])
    else:one_run(*sys.argv[1:4],int(sys.argv[4]))
