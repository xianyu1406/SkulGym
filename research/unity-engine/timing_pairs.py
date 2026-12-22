"""Change wall pace only, with a pre-recorded exogenous timing stream.
This test cannot by itself validate a free-running agent on an unseen scenario.
"""
from time_tape import *
from confirm_review import summarized
from collections import Counter

def encode_intervals(t):
    must(t.end['mode']=='full' and t.layout['random'] and proof(t.slot)['complete'],'source')
    must(np.all(t('speed')==1)and len(set(t('room')))==1,'constant-speed and single-room record')
    must(t.spec['options']['extra'].get('LAB_NO_CAPTURE')=='1','native reference')
    delay=int(t.spec['options']['extra'].get('LAB_SETTLE_AT',0))
    x=np.column_stack((t('delta'),t('unscaled'),t('rawClock')-t('rawClock')[0])).astype('<f4')
    must(240<=len(x)<=7200 and np.isfinite(x).all() and 0<=delay<=120 and x[0,2]==0,'length')
    must(((x[:,:2]>0)&(x[:,:2]<.25)).all()and np.all(np.diff(x[:,2])>0)and np.max(np.diff(x[:,2]))<.25,'range')
    must(np.array_equal(x[:,0],t('delta'))and np.array_equal(x[:,1],t('unscaled')),'capture precision')
    return struct.pack('<iii',0x42545053,len(x),delay)+x.tobytes()
def prepare(label,build,inputs,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    out=e/'核验'/slug(label);out.mkdir()
    must(0<len(inputs)<=8 and time.time()<until<=time.time()+86400,'finite')
    measured={};jobs=[]
    for n,name in enumerate(inputs):
        p=e/'实验'/slug(name);a=Trace(p/'slot01')
        s=read(p/'safety.json')
        must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults'],'source')
        path=out/name;path.mkdir()
        script=path/'input.bin';timecode=path/'input.times'
        shutil.copyfile(a.slot/'actions.bin',script)
        tapetest(a,script)
        payload=encode_intervals(a)
        with timecode.open('xb') as f:f.write(payload)
        measured[name]=dict(source=sha(a.slot/'meter-000.f64'),tape=sha(script),clock=sha(timecode),frames=a.num,case=a.end['case'])
        order=('b1','a1','a2','b2')if n%2 else ('a1','b1','b2','a2')
        for slot in order:
            tag=slug('%s_%02d%s'%(label,n+1,slot))
            pace='paced'if slot.startswith('a')else'free'
            settings=dict(LAB_RANDOM='1',LAB_CALLBACKS='1',LAB_CLOCK='simulation',LAB_REPLAY_DELAY='1',LAB_TRACE_RATE=pace)
            jobs.append([tag,'--build',build,'--mode','full','--case',a.end['case'],'--threads','1','--batch','480',
                         '--frames',str(a.num),'--tape',str(script),'--extra',json.dumps(settings,separators=(',',':'))])
    save(e/'work'/(label+'.json'),dict(jobs=jobs,inputs=measured,order=inputs,driver=sha(here/'engine_run.py'),
       capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),versions={build:sha(d/'builds'/build/'bin/SkulGym.dll')},
       design=sha(e/'基准/design02.json'),issued=stamp(),until=until,code=sha(Path(__file__)),
       purpose='Measured delta, unscaled and elapsed clock channels. Same input and same time tape, independent cold starts at paced and maximum wall throughput. Check natural within-arm drift and between-arm drift.'))
    print('FROZEN',label,len(jobs),sum(x['frames']for x in measured.values())*4)

def review(label):
    e=envroot('SKUL_EVIDENCE')
    q=read(e/'work'/(slug(label)+'.json'));out=e/'核验'/label
    trials=[];panels=[]
    for i,name in enumerate(q['order']):
        spec=q['inputs'][name]
        ref=Trace(e/'实验'/name/'slot01');tape=out/name/'input.bin'
        must(sha(tape)==spec['tape'] and sha(tape.with_suffix('.times'))==spec['clock']and sha(ref.slot/'meter-000.f64')==spec['source'],'schedule integrity')
        group={};arm_rates={}
        for role in ('a1','a2','b1','b2'):
            k='%s_%02d%s'%(label,i+1,role)
            d=e/'实验'/k;v=Trace(d/'slot01')
            control=table(v.slot/'replay-clock.tsv');s=read(d/'safety.json')
            must(not s['faults']and s['save_unchanged']and s['original_binaries_unchanged']and s['no_clients'],'clean exit')
            must(control['samples']==control['applied']==ref.num==v.num and control['restoredHz']==60 and
                 control['paced']==int(role.startswith('a'))and proof(v.slot)['complete'],'clock and callbacks')
            must(control['waited']+control['late']==(v.num-1 if control['paced']else 0),'wall tracking')
            keys=tapetest(v,tape);must(not any(keys[field]for field in ('held_errors','unread','bind_errors','gaps','sensor_errors')),'keys')
            stats=intrinsic(ref,v)
            trials.append(dict(run=k,arm=role,script=name,delivery=keys,clock=control,rate=v.end['rate'],baseline=stats))
            group[role]=v;arm_rates[role]=v.end['rate']
        pairs={}
        for l,r in [('a1','a2'),('b1','b2'),('a1','b1'),('a2','b2'),('a1','b2'),('a2','b1')]:
            a,b=group[l],group[r]
            m=intrinsic(a,b);m['normalized']=summarized(a,b)
            pairs[l+'_'+r]=m
        relative=math.sqrt((arm_rates['b1']*arm_rates['b2'])/(arm_rates['a1']*arm_rates['a2']))
        panels.append(dict(source=name,ratio=relative,comparisons=pairs))
        print(name,round(relative,2),'x','first projection',[(k,v['first'])for k,v in pairs.items()])
    save(out/'replay-pairs.json',dict(cases=panels,panels=trials,code=sha(Path(__file__))))
    print('PASS paired replay',len(trials))
if __name__=='__main__':review(sys.argv[1])
