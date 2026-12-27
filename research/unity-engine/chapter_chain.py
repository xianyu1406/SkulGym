"""Reconstruct native progress from episode controls, cold files and sampled boundary evidence."""
from pathlib import Path
import json,sys,hashlib,math,struct,gzip,collections

def verify(z,text):
    if not z:raise ValueError(text)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def totals(row):
    series=row['samples'];a=series[0];b=series[-1];end=row['proof']
    verify(a['control']==0 and a['wall']==0 and b['control']==row['count'] and
        all(0<v['control']-u['control']<=360 and v['wall']>=u['wall'] and v['game']>=u['game']
          for u,v in zip(series,series[1:])),'clock discontinuity')
    verify(all(type(x['control'])is int and x['hp']>=0 and x['limit']>0 and
        0<=x['clues']<=6 and x['room']>=0 and x['cash']>=0 and x['bones']>=0 and x['quartz']>=0 for x in series),'values')
    verify(row['confirmed']+row['missing']+row['mismatches']==row['readings']-1 and
        min(row[k]for k in ('confirmed','missing','mismatches'))>=0,'coverage')
    verify(row['host']>=b['wall']+row['post_seconds']-.01 and b['wall']>0 and row['peak']>0 and row['cpu']>0,'cost')
    awards=row['events']
    verify(all(0<=t<=row['count']for t in awards.values())and row['level']>=0,'time')
    fresh=bool(0<awards.get('dark',-1)<awards.get('king',-1)<=b['control'])
    committed=bool(end['exported']and end['clean_reload']and end['same_bytes']and not end['in_progress'])
    victory=bool(committed and b['hp']>0 and end['result_screen']and end['status']=='victory'and
        end['returned']and end['mirror_after']>=row['level']and end['wins_after']>end['wins_before'])
    achieved=bool(victory and fresh and end['permanent_after']and end['dark_after']>=row['level']
       and not end['permanent_before']and end['dark_before']<row['level']and
       0<awards.get('six_clues',-1)<awards['dark'] and a['clues']<6 and b['clues']==6)
    verify(achieved==row['joint_checked'],'independent target test')
    verify(row['mismatches']==0 and (not achieved or end['permanent_after']and not end['in_progress']),'integrity')
    phases=[]
    for j,v in enumerate(series):
        if not phases or phases[-1]['chapter']!=v['chapter']:
            phases.append(dict(chapter=v['chapter'],start=v['control'],active_at=v['wall'],timer_at=v['game'],room=v['room']))
    for j,current in enumerate(phases):
        nxt=phases[j+1] if j+1<len(phases)else dict(start=b['control'],active_at=b['wall'],timer_at=b['game'])
        current.update(controls=nxt['start']-current['start'],seconds=round(nxt['active_at']-current['active_at'],4),
          game=nxt['timer_at']-current['timer_at'])
    verify(sum(x['controls']for x in phases)==b['control'] and sum(x['game']for x in phases)==b['game']-a['game'],'partition')
    return dict(chapters=phases,dual_events=fresh,reopened=committed,cleared=victory,achieved=achieved,
       timer_s=b['game']-a['game'],active_s=b['wall'],observations=len(series),hp=b['hp'],controls_hz=b['control']/b['wall'],
       nominal=b['control']/60/b['wall'],game_ratio=(b['game']-a['game'])/b['wall'],total_ratio=(b['game']-a['game'])/row['host'])
def verify_doc(bundle):
    verify(bundle['schema']=='chapter-chain/v1' and bundle['runs']and
        len({r['input']for r in bundle['runs']})==len(bundle['runs']),'different command streams')
    costs=collections.Counter()
    for row in bundle['runs']:
        v=totals(row);verify(v==row['summary'],'recount')
        costs.update(count=row['count'],host=row['host'],cpu=row['cpu'],achieved=int(v['achieved']))
    return dict(costs)
def collect(folder,proof):
    ref=read(proof);sub=folder/'play-0001';cold=folder/'reopen-0001'
    start=read(folder/'initial/observed.json');new=read(cold/'observed.json')
    ep=read(sub/'episode.json');status=read(folder/'report.json');last=ep['end']
    verify(ref['origin']==sha(folder/'opening.dat')and ref['cold']==sha(cold/'observed.json')and ref['episode']==sha(sub/'episode.json')
        and ref['report']==sha(folder/'report.json')and ref['trace']==sha(sub/'states.jsonl.gz')and ref['inputs']==sha(sub/'actions.bin')
        and ref['monitor']['monitor']==sha(sub/'settlement.jsonl')and ref['event']==ep['encounter']and
        status['game_status']==ref['status']==ep['status'],'native evidence')
    keys=(sub/'actions.bin').read_bytes()
    verify(len(keys)==last['frame']*4 and all(m[0]<262144 and m[0]&3!=3 and m[0]&12!=12 for m in struct.iter_unpack('<I',keys)),'keys')
    matched=unseen=wrong=reads=0;prev=-1;changes=[];marks={}
    with gzip.open(sub/'states.jsonl.gz','rb')as f:
        for line in f:
            p=json.loads(line);t=p['frame'];reads+=1
            verify(prev<t<last['frame']and not p['sensorError']and 0<=p['clues']<=63,'observations')
            if t:
                if p['sampled']==262143:
                    if p['held']==struct.unpack_from('<I',keys,(t-1)*4)[0]:matched+=1
                    else:wrong+=1
                else:unseen+=1
            else:verify(prev==-1 and p['clues']==start['clues'],'initial')
            prev=t;score=int(p['clues']).bit_count()
            if not changes or score!=changes[-1][1]:changes.append((t,score))
            for key,value in (('six_clues',score==6),('clear',p['wins']>start['mirrorWins']),('door',p['hiddenDoor']),
                               ('encounter',p['hiddenSeen']),('king_live',p['emperorCleared'])):
                if value:marks.setdefault(key,t)
    verify(reads>0 and ref['confirmed_samples']==matched+wrong and unseen==ref['unobserved']and ref['drift']==wrong,'sampling')
    for name,k in (('dark','darkDefeatFrame'),('king','emperorDefeatFrame')):
        if last[k]>0:marks[name]=last[k]
    samples=[];at=0
    for raw in (sub/'progress.jsonl').read_bytes().splitlines():
        v=json.loads(raw);t=v['frame']
        while at+1<len(changes)and changes[at+1][0]<=t:at+=1
        samples.append(dict(control=t,wall=round(v['activeSeconds'],6),game=v['playSeconds'],hp=v['hp'],limit=v['maxHp'],
             room=v['room'],chapter=v['chapter'],skull=v['skull'],backup=v['nextSkull'],clues=changes[at][1],
             bones=v['bones'],cash=v['gold'],quartz=v['darkQuartz'],bosses=v['bossKills'],dmg=v['damage'],taken=v['taken']))
    verify(v['frame']==last['frame']and v['hp']==last['hp']and v['outcome']==ep['status']and
           len(samples)==ep['clock']['samples']and ep['clock']['controls']==t,'end')
    archive=sub/'native-slot/checkpoint.dat';other=cold/'native-slot/source.dat'
    story=dict(exported=archive.is_file(),clean_reload=status['runs'][0]['verified']and
            all(read(cold/'protection.json').values())and archive.resolve()!=other.resolve()and not archive.samefile(other),
        same_bytes=ref['export']==sha(archive)==sha(folder/'latest.dat')==sha(other),in_progress=new['continued'],
        status=ep['status'],returned=bool(ep.get('terminal_input',{}).get('home')),
        result_screen=last['resultSource']in ('UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show'),
        mirror_after=new['highestMirror'],wins_before=start['mirrorWins'],wins_after=new['mirrorWins'],
        permanent_before=start['emperorEnding'],permanent_after=new['emperorEnding'],
        dark_before=start['hiddenLevel'],dark_after=new['hiddenLevel'],goal=ref['verdict'],missing=ref['missing'])
    evidence=dict(label=ref['tag'],input=ref['inputs'],initial=ref['origin'],receipt=sha(proof),log=sha(sub/'progress.jsonl'),
       level=last['difficulty'],count=t,confirmed=matched,missing=unseen,mismatches=wrong,readings=reads,
       samples=samples,events=marks,proof=story,joint_checked=bool(ref['complete']),unlocks=ref['unlocks'],
       peak=max(x['peak']for x in ref['clients']),host=sum(x['elapsed']for x in ref['clients']),cpu=sum(x['cpu']for x in ref['clients']),
       exceptions=ref['monitor']['exceptions'],post_seconds=ep['terminal_input']['seconds'],batches=ep['terminal_input']['batches'])
    evidence['summary']=totals(evidence)
    return evidence
if __name__=='__main__':
    for path in sys.argv[1:]:
        doc=read(Path(path));print(verify_doc(doc))
