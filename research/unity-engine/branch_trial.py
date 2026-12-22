"""Finite, action-only counterfactual experiments. Accept or refuse before sending the suffix."""
from engine_run import *
from prefix_gate import compare,signals
def branch(tag,case,source,cut,span,clock='wall',workers=1):
    must(0<cut<=1200 and 0<span<=1200,'bounded engineering split')
    must(clock in ('wall','simulation'),'clock')
    h=Controller(slug(tag))
    game=None
    try:
        home=h.out/'slot01';home.mkdir()
        script=h.e/'实验'/slug(source)/'slot01/actions.bin';ref=read(script.parent.parent/'manifest.json')
        spec=h.spec['cases'][case]
        must(spec==ref['case'],'script condition')
        count=cut+span;raw=script.read_bytes()[:count*4]
        must(len(raw)==count*4,'source too short')
        # Change an input only after the gate. Preserve the remaining native timeline.
        movements={'anchor':None,'repeat':None,'left':1,'right':2,'jump':16,'repeat_end':None}
        choices=[]
        for label,action in movements.items():
            data=bytearray(raw)
            if action is not None:
                for j in range(cut,cut+min(span,18)):
                    value=struct.unpack_from('<i',data,j*4)[0]
                    if action==16:value|=16
                    else:value=(value&~3)|action
                    struct.pack_into('<i',data,j*4,value)
                must(data!=raw,'degenerate counterfactual')
            must(data[:cut*4]==raw[:cut*4],'different prehistory')
            choices.append((label,bytes(data)))
        inp=home/'input.bin';inp.write_bytes(raw)
        opt=argparse.Namespace(label=tag,mode='witness',build='branch01',case=case,frames=count,slots=1,repeats=len(choices),threads=workers,
                 tape=str(inp),batch=cut,timeout=300,emit=False,
                 extra={'LAB_CLOCK':clock,'LAB_CUT':str(cut),'LAB_REPLY':'1','LAB_RANDOM':'1','PILOT_DECISION_LOG':'no'})
        settings=dict(vars(opt),tape=None)
        save(h.out/'manifest.json',dict(options=settings,case=spec,start=stamp(),script=sha(script),arms=[dict(name=k,sha=hashlib.sha256(buf).hexdigest())for k,buf in choices],
                 code=sha(Path(__file__)),check=sha(here/'prefix_gate.py'),driver=sha(here/'engine_run.py')))
        save(home/'start.json',spec['wallet'])
        h.open();game=Game(h,1,home,opt);game.launch()
        from pilot.options import verify_profile
        launches=[]
        for i,(label,content)in enumerate(choices):
            p=home/('e%03d'%i);p.mkdir()
            inp.write_bytes(content);(p/'requested.bin').write_bytes(content)
            replay_mask(inp,count)
            h.protect();h.phase[1]='reset';t0=time.perf_counter()
            s=game.conn.call('reset',**spec['request'])['state']
            t1=time.perf_counter();save(p/'entry.json',s)
            verify_profile(s,spec['request']['difficulty'],spec['request']['techMask'])
            must(s['frame']==0 and s['seed']==spec['request']['seed']and s['traits']==spec['request']['traits'],'reset')
            h.phase[1]='prefix';beg=time.perf_counter()
            v=game.conn.call('auto',frames=cut)['state'];at=time.perf_counter()
            save(p/'fence.json',v)
            must(v['frame']==cut and not v['outcome'] and not v['stop'] and not v.get('sensorError'),'incomplete prefix')
            verdict=compare(home,0,i,cut)
            checked=time.perf_counter()
            verdict.update(validation=checked-at,received=stamp())
            save(p/'decision.json',verdict)
            must(checked-at<10,'gate exceeded pause bound')
            # A rejection never receives another movement command.
            executed=0;suffix_time=None
            if verdict['eligible']:
                h.protect();h.phase[1]='accepted';start=time.perf_counter()
                v=game.conn.call('auto',frames=span)['state']
                suffix_time=time.perf_counter()-start
                executed=v['frame']-cut
                must(executed==span or (0<executed<span and bool(v['outcome']or v['stop'])),'suffix extent')
            else:h.phase[1]='rejected'
            save(p/'latest.json',v)
            elapsed=time.perf_counter()-t0
            item=dict(index=i,arm=label,reset_seconds=t1-t0,prefix_seconds=at-beg,checking=verdict['validation'],release_time=checked-t0,accepted=verdict['eligible'],
                  first=verdict['first_event'],suffix_seconds=suffix_time,suffix_frames=executed,end=v['frame'],wall=elapsed,endpoint={k:v.get(k) for k in
                  ('room','chapter','x','y','hp','gold','taken','damage','kills','bossKills','skull','nextSkull','outcome')})
            launches.append(item);save(p/'result.json',item)
            print(tag,i,label,'accepted',item['accepted'],round(item['release_time'],3),'s',item['first'],executed,flush=True)
        close=game.close();game=None
        must(close['code']==0 and not close['error']and not close['forced'],'shutdown')
        # Read back the exact commanded suffixes and detect a command after a rejection.
        for i,(label,content)in enumerate(choices):
            item=launches[i];n=item['end']
            path=home/('meter-%03d'%i)
            spec=path.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()[0].split()
            layout=struct.Struct('<%dd'%len(spec))
            log=path.with_suffix('.f64').read_bytes()
            must(len(log)==layout.size*n,'unexpected input count')
            for j,row in enumerate(layout.iter_unpack(log)):
                val=lambda k:row[spec.index(k)]
                cmd=struct.unpack_from('<i',content,4*j)[0]
                must(val('tick')==j and val('mask')==val('held')==cmd and val('sampled')==262143 and val('unityNext')==val('unity')+1 and val('bind')==val('unity'),'state mismatch')
            must(bool(n>cut)==item['accepted'],'alternative launch before permission')
        save(h.out/'branches.json',dict(coverage=launches,cut=cut,span=span,launcher=read(home/'ready.json'),startup=read(home/'ready.json')['startup']))
        print('PASS checked prefixes',sum(v['accepted']for v in launches),len(launches))
    except BaseException as exc:
        save(h.out/'failure.json',dict(kind=type(exc).__name__,message=str(exc)[:400],trace=traceback.format_exc()[-800:]));raise
    finally:
        try:
            if game:game.close()
        finally:h.close()
if __name__=='__main__':
    tag,case,source,n,k,mode=sys.argv[1:]
    branch(tag,case,source,int(n),int(k),mode)
