"""Separate simulated duration, input count, real wait and changes in productive work."""
from timelines import context
from time_review import *

def intervals(p,t):
    with p.open(encoding='utf-8-sig')as f:
        entries=[{k:int(v)for k,v in line.items()}for line in csv.DictReader(f,delimiter='\t')]
    must(entries,'missing transitions');cursor=0;total=0.;occupied=Counter();late=0
    counts={k:0 for k in ['paused','async','map_unavailable','paced','unrestricted']}
    for row in entries:
        a,b,z=row['from'],row['until'],row['flags']
        must(cursor==a and b>a and 0<=z<8 and row['frequency']==t.frequency,'partition')
        must(np.all((t('speed')[a:b]==0)==bool(z&1)),'frozen state disagrees')
        cursor=b;occupied[z]+=b-a
        for k,mask in [('paused',1),('async',2),('map_unavailable',4)]:
            if z&mask:counts[k]+=b-a
        if not z:counts['unrestricted']+=b-a
        counts['paced']+=row['paced']
        must(row['paced']+row['late']<=b-a,'count')
        total+=row['wait']/row['frequency'];late+=row['late']
    must(cursor==t.num and total<=t.end['wall']+.2,'budget')
    return dict(phase_ticks=counts,distinct_flags=occupied,accounted=cursor,segments=len(entries),delay_s=total,
          late=late,first_intervals=entries[:32],hz=entries[0]['rate'])
def readcase(d,cmd):
    t=Trace(d/'slot01');info=context(t)
    settings=t.spec['options']['extra']
    if '--tape'in cmd:
        script=cmd[cmd.index('--tape')+1]
        must(script.startswith('@runs/'),'script root')
        source=d.parent/script[6:]
        tapetest(t,source)
    p=t.slot/'transitions-000.tsv'
    flags=intervals(p,t)if p.exists()else None
    at=info['observed']['first_sample_with_encounter']
    entry=info['firsts']['room']
    tick=at if at is not None else t.num
    wall=(t('endstamp')[max(0,tick-1)]-t('stamp')[0])/t.frequency
    logic=float(np.sum(t('delta')[:tick]))
    marker=int(np.sum(t('speed')[:tick]==0))
    q=dict(label=d.name,case=t.end['case'],mode=t.end['mode'],clock=settings.get('LAB_CLOCK','wall'),
       script=cmd[cmd.index('--tape')+1]if '--tape'in cmd else None,phase=settings.get('LAB_WAIT_FOR','off'),applied=flags,
       ticks=t.num,entry=at,first_room_change=entry,control_until_entry_s=float(wall),scaled_until_entry_s=logic,
       pause_until_entry=marker,rate=t.end['rate'],equiv=info['logic_rate'],wall=t.end['wall'],
       before_rng=[int(t('random'+name)[0])for name in 'ABCD'],check=info['checks'],end=info['endpoint'],terminal=t.end['terminal'],
       transitions=info['observed']['transitions'][:14],pressed_use=info['use']['applied']['steps'],
       native_fps=info['readback'],timeline=sha(t.slot/'meter-000.f64'))
    return q
def review(label,protocols):
    e=envroot('SKUL_EVIDENCE');by=[]
    for key in protocols:
        spec=read(e/'work'/(slug(key)+'.json'))
        for cmd in spec['jobs']:
            d=e/'实验'/slug(cmd[0]);s=read(d/'safety.json')
            must(not s['faults']and s['save_unchanged']and s['no_clients']and s['original_binaries_unchanged'],'exit')
            q=readcase(d,cmd);by.append(q)
            print(q['label'],q['entry'],q['pause_until_entry'],round(q['control_until_entry_s'],2),round(q['rate'],2),q['end']['room'],q['end']['skull'])
    folder=e/'核验'/slug(label);folder.mkdir()
    save(folder/'exposure.json',dict(launches=by,protocols={k:sha(e/'work'/(k+'.json'))for k in protocols},code=sha(Path(__file__))))
    print('PASS domains',len(by))
if __name__=='__main__':review(sys.argv[1],sys.argv[2:])
