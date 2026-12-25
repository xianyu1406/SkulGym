"""Reverify input/clock control for runs whose result includes CPU learner drainage."""
from scratch import *
from time_review import discontinuities
def validate(home):
    slot=home/'slot01';s=read(home/'manifest.json');v=read(home/'micro.json')
    ok=read(home/'safety.json')
    must(ok['no_clients']and ok['original_binaries_unchanged']and ok['save_unchanged']and not ok['faults'],'safety')
    layout=(slot/'meter-000.layout').read_text(encoding='utf-8-sig').splitlines()
    must(layout[3]=='Null'and layout[4]=='learn'and int(layout[6])==(s['options']['threads'] or 31),'configuration')
    fields=layout[0].split();a=np.memmap(slot/'meter-000.f64',dtype='<f8',mode='r').reshape(-1,len(fields))
    def data(name):return a[:,fields.index(name)]
    log=recording_root(slot,s['options']['extra'])
    history=np.fromfile(log/'actions.bin',dtype='<i4')
    must(len(a)==v['frames']==len(history)and np.isfinite(a).all()and np.array_equal(data('tick'),np.arange(len(a))),'samples')
    for k in ('mask','proposed','held'):must(np.array_equal(data(k),history),'action stream mismatch')
    must(np.all(data('sampled')==262143)and np.all(data('readerr')==0),'readbacks')
    must(np.all((data('unity')==data('bind'))&(data('unityNext')==data('unity')+1))and np.all(np.diff(data('unity'))==1),'tick gaps')
    must(np.all(np.abs(data('delta')-data('speed')/60)<1e-5),'clock')
    must(v['controller']==sha(envroot('SKUL_LAB')/'stage9b/models/forecast.json')and v['scratch_hash']!=v['initial'],'frozen learner')
    must(v['updates']==math.ceil(v['eligible']/v['batch'])and v['raw_samples']*224==(log/'experience.f32').stat().st_size,'update count')
    dt=np.diff(data('stamp'))*1e6/int(layout[1])
    return dict(tag=home.name,case=s['options']['case'],build=s['options']['build'],configuration=s['options']['extra'],
        frames=len(a),mode=v['mode'],eligible=v['eligible'],updates=v['updates'],controlled=v['active_throughput'],
        processed=v['eligible_per_second'],startup_inclusive=v['wall_throughput'],end_to_end=v['active'],
        extraction=v['extracts'],optimizer=v['optimizer'],wait=v['drain'],python=v['python_cpu'],timing=summary(dt.tolist()),
        cpu=v['learner_cpu'],lag=v['queue_latency'],workers=int(layout[6]),logic_speed=float(data('delta').sum())/v['active'],
        clock=discontinuities(data),meter=sha(slot/'meter-000.f64'),replayed=sha(home/'micro.json'))
def report(label,names):
    root=envroot('SKUL_EVIDENCE')
    results=[]
    for tag in names:
        q=validate(root/'实验'/slug(tag));results.append(q)
        print(tag,q['frames'],q['eligible'],round(q['controlled'],1),round(q['processed'],1),q['updates'])
    dest=root/'核验'/slug(label);dest.mkdir()
    save(dest/'updates.json',results)
    print('PASS engineering samples',sum(r['eligible']for r in results))
if __name__=='__main__':report(sys.argv[1],sys.argv[2:])
