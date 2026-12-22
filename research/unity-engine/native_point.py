"""Measure native, campaign-level checkpoints from an independent blank slot.

No arbitrary source files. Use the frozen game's existing private-slot support.
A successful campaign load is not evidence of a mid-frame state clone.
"""
from engine_run import *
class Native(Game):
    def environment(self):
        base=super().environment()
        private=self.out/'native-slot'
        must(private.is_dir()and private.resolve()==private and
             (private/'.pilot-private').read_bytes()==b'private-v1','private area required')
        base['PILOT_NATIVE']='copy' if (private/'source.dat').is_file()else 'blank'
        return base

def view_delta(a,b):
    return sorted(k for k in sorted(set(a)|set(b))if a.get(k)!=b.get(k)or (k in a)!=(k in b))
def allowed_point(parent,label):
    at=parent/slug(label);f=at/'slot01/native-slot/checkpoint.dat'
    meta=read(at/'checkpoint.json')
    report=read(at/'safety.json')
    must(report['save_unchanged'] and report['original_binaries_unchanged'] and not report['faults'] and report['no_clients'],'unverified previous job')
    must(meta['family']=='lab_blank_v1'and not meta['input']and f.resolve()==f and f.is_file()and 0<f.stat().st_size<=2**24 and
         f.stat().st_nlink==1 and meta['sha']==sha(f),'untrusted checkpoint')
    return f,meta

def stage(home,source):
    place=home/'native-slot';place.mkdir()
    must(place.resolve()==place,'unlinked test directory')
    with (place/'.pilot-private').open('xb')as f:f.write(b'private-v1')
    if source:
        p=place/'source.dat'
        with p.open('xb')as o,source.open('rb')as i:shutil.copyfileobj(i,o)
        must(sha(p)==sha(source)and not p.samefile(source),'staging verification')
    return place
def benchmark(tag,frames,source='',workers=1):
    must(0<frames<=120000 and workers in (0,1,2),'engineering budget')
    origin=envroot('SKUL_EVIDENCE')/'实验'
    if source:proof,expected=allowed_point(origin,source)
    else:proof=expected=None
    h=Controller(slug(tag));g=None
    try:
        home=h.out/'slot01';home.mkdir()
        timer=time.perf_counter;copied=timer()
        place=stage(home,proof)
        staging=timer()-copied
        opt=argparse.Namespace(mode='auto',build='stock',threads=workers,case='castle',slots=1,frames=frames,repeats=1,tape=None,extra={})
        save(h.out/'manifest.json',dict(options=vars(opt),started=stamp(),kind='private native campaign',input=source,input_hash=sha(proof)if proof else None,
              driver=sha(here/'engine_run.py'),code=sha(Path(__file__))))
        h.open();start=timer()
        g=Native(h,1,home,opt)
        g.launch()
        must(g.current['isolated']and g.binary==h.ctrl['files']['bin/SkulGym.dll'],'bridge identity')
        h.phase[1]='campaign'
        at=timer()
        initial=g.conn.call('inspect')['campaign'];observed=timer()
        save(home/'before.json',initial)
        if expected:
            changes=view_delta(initial,expected['exported'])
            # CampaignView.kind is assigned from the launch mode, not the save.
            # Require the exact blank -> copy transition and all other fields equal.
            meta_ok=(expected['exported'].get('kind')=='blank'and initial.get('kind')=='copy')
            save(home/'roundtrip.json',dict(fields=len(initial),changed=changes,expected_mode_only=meta_ok and changes==['kind'],prior=expected['sha']))
            must(meta_ok and changes==['kind'] and len(initial)==len(expected['exported'])==39,
                 'native read/write changed view '+str(changes))
        h.protect()
        start_resume=timer();state=g.conn.call('resume')['state'];loaded=timer()
        must(state['frame']==0 and state['traits']==initial['witch']and not state.get('sensorError'),'native start condition')
        save(home/'entry.json',state)
        if initial['continued']:
            must(state['difficulty']==(initial['selectedMirror']if initial['mirrorMode']else -1),'difficulty')
            for key,src in [('skull','first'),('nextSkull','second')]:
                must((state.get(key)or'')==(initial.get(src)or''),'equipped skull')
        endpoint=('frame','chapter','room','map','difficulty','traits','hp','maxHp','gold','bones','skull','nextSkull','items','darkQuartz','kills','taken','damage')
        summary0=dict(family='lab_blank_v1',staging=staging,read=observed-at,ready=g.current['startup'],resume=loaded-start_resume,
             from_launch=loaded-start,input=source,initial=initial,entry={k:state.get(k) for k in endpoint})
        start_play=timer();checkpoints=[]
        while state['frame']<frames and not state['stop']and not state['outcome']:
            h.protect()
            n=state['frame'];amount=min(480,frames-n)
            state=g.conn.call('auto',frames=amount)['state']
            must(n<state['frame']<=n+amount and (state['frame']==n+amount or state['stop']or state['outcome']),'input progress')
            must(not state.get('sensorError')and not state.get('rookie'),'state')
            h.phase[1]='native/'+state['chapter']+'/'+str(state['frame'])
            if not source:
                hold=g.conn.call('inspect')['campaign']
                checkpoints.append([state['frame'],state['room'],hold['continued'],hold['chapterIndex'],hold['nodeIndex']])
                if hold['continued']and hold.get('first')and state['chapter']and 'Chapter'in state['chapter']and state['map']and state['frame']>=1920:
                    break
        last=timer()
        save(home/'latest.json',state)
        meta=g.conn.call('inspect')['campaign'];save(home/'after.json',meta)
        summary0.update(frames=state['frame'],seconds=last-start_play,terminal=state['outcome']or('stalled'if state['stop']else'bounded'),
                       endpoint={k:state.get(k) for k in endpoint},visits=checkpoints)
        if not source:
            must(not state['outcome'],'terminal requires a dedicated settlement protocol')
            h.protect();h.phase[1]='export'
            t=timer();written=g.conn.call('export')['campaign'];elapsed=timer()-t
            f=place/'checkpoint.dat'
            must(f.resolve()==f and f.is_file()and f.stat().st_nlink==1 and 0<f.stat().st_size<=2**24,'export')
            summary0.update(exported=written,sha=sha(f),size=f.stat().st_size,export_seconds=elapsed,changed_on_write=view_delta(meta,written))
        status=g.close();g=None
        must(status['code']==0 and not status['error']and not status['forced'],'shutdown')
        if source:
            must(sha(proof)==expected['sha']==sha(place/'source.dat'),'original private bytes')
        must((home/'actions.bin').stat().st_size==4*state['frame'],'binding length')
        save(h.out/'checkpoint.json',summary0)
        print('PASS native',tag,'initial continued',initial['continued'],'final persisted',meta['continued'],
              'controlled',state['frame'],'resume',round(summary0['resume'],4),'export',round(summary0.get('export_seconds',0),4))
    except BaseException as exc:
        save(h.out/'failure.json',dict(kind=type(exc).__name__,message=str(exc)[:480],stack=traceback.format_exc()[-1000:]));raise
    finally:
        try:
            if g:g.close()
        finally:h.close()
if __name__=='__main__':benchmark(sys.argv[1],int(sys.argv[2]),*sys.argv[3:4])
