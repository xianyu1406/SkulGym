"""Summarise real encounters for strategy comparison. Results are observational and group-labelled."""
from pathlib import Path
import sys,math,re,gzip,json,collections,itertools,hashlib
try:
    from orjson import loads as fast_load
    def loads(item):
        try:return fast_load(item)
        except ValueError:return json.loads(item)
except ImportError:from json import loads
def group(s):
    enemies=s.get('enemies') or []
    kinds=[int(enemies[i+7]) for i in range(0,len(enemies),13) if enemies[i+4]>0 and enemies[i+8]+enemies[i+9]>.03]
    return 'boss' if 3 in kinds else 'elite' if 2 in kinds else 'normal' if any(k in (0,1,4) for k in kinds) else ''
def family(n):
    return re.sub(r'_[2-5]$','',n or '').casefold()
def samples(trial):
    p=trial/'states.jsonl.gz';info=loads((trial/'result.json').read_bytes())
    if info['kind']!='dev' or info['practice'] or not p.is_file() or info.get('audited') is False or info['status'] in ('error','user_stop') or info['name']=='n006':return
    with gzip.open(p,'rb') as f:
        for room,section in itertools.groupby(map(loads,f),key=lambda r:r['room']):
            start=last=None;opponents={};main=collections.Counter();foes=collections.Counter()
            kind='normal';pts=[];max_obs=0;time=loss=recovery=0
            inscriptions=[]; max_active=0; observed_actor_tags=collections.Counter()
            for s in section:
                if not s.get('map') or s.get('blocked') or not s['chapter'] or 'Castle' in s['chapter']:continue
                active=group(s)
                if not active:continue
                if start is None:start=s
                if s.get('inscriptions') and not inscriptions:inscriptions=s['inscriptions']
                if s.get('enemyBodies') and len(observed_actor_tags)<128:
                    for i,tag in enumerate(s['enemyBodies']):
                        if s['enemies'][i*13+7] in (2,3):observed_actor_tags[tag.replace('(Clone)','')]+=1
                if active=='elite' and kind=='normal' or active=='boss':kind=active
                if last is not None:
                    dt=min(60,max(0,s['frame']-last['frame']))
                    loss+=max(0,last['hp']-s['hp'])
                    recovery+=max(0,s['hp']-last['hp'])
                    time+=dt
                    main[family(last['skull'])]+=dt
                last=s;pts.append((s['frame'],s['damage'],s['hp']))
                e=s['enemies'];n=0
                for k,name in enumerate(s['enemyNames']):
                    if e[k*13+7]>=5 or e[k*13+4]<.01:continue
                    n+=1;ident=s['enemyIds'][k]
                    if ident not in opponents:
                        opponents[ident]=e[k*13+5];foes[name]+=1
                max_obs=max(max_obs,n)
            if start is None or time<90 or last['damage']-start['damage']<=0:continue
            if not start['chapter'][-1].isdigit():continue
            duration=time/60;damage=last['damage']-start['damage']
            hp=start['hp'];cap=start['maxHp']
            end=room==info['last']['room']
            lost_life=last['revives']>start['revives'] or end and info['status']=='death'
            incoming=last['taken']-start['taken']
            cl=int(start['chapter'][-1]);prefix=start['difficulty']
            left=main.most_common(2)
            team=sorted([family(start['skull']),family(start['nextSkull'])])
            tr=dict(name=info['name'],seed=info['request']['seed'],policy=info['policy'],mode=prefix,
                 chapter=cl,room=room,kind=kind,map=start['map'],enemies=len(opponents),max_group=max_obs,
                 threat=sum(opponents.values()),foes=dict(foes),duration=round(duration,2),damage=round(damage),dps=round(damage/duration,2),
                 start=round(hp),cap=round(cap),finish=round(last['hp']),loss=round(loss),recovery=round(recovery),incoming=round(incoming),
                 life_lost=lost_life,end=info['status'] if end else 'passed',style=info['style'],skull=family(start['skull']),partner=family(start['nextSkull']),
                 team=team,activity=dict(main),tier=start.get('rank',''),backup=start.get('otherRank',''),
                 inscriptions=inscriptions,powers=start.get('upgrades',[]),gold=start.get('gold'),head_type=start.get('category'),boss_tags=list(observed_actor_tags),
                 at_revive=start.get('revives',0),essence=start.get('essence') or '',stage=start['stage'],tech=start.get('tech') or [],
                 physical_scale=start.get('physicalScale',0),magic_scale=start.get('magicScale',0),traits=start.get('traits') or [],
                 skills=[x for x in [start.get('skill1'),start.get('skill2'),start.get('otherSkills')] if x],
                 inventory=start['slots'],gear_count=len(start['items']),buttons=[pts[0][0],pts[-1][0]],trace=info['trace'])
            yield tr
def main():
    root=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
    for trial in sorted(root.iterdir()):
        if not trial.is_dir() or not (trial/'result.json').exists() or trial.name.startswith('play-'):continue
        f=out/(trial.name+'.json')
        if f.exists() and f.stat().st_mtime>=Path(__file__).stat().st_mtime:continue
        rows=list(samples(trial))
        if not rows:continue
        f.write_text(json.dumps(rows,ensure_ascii=False,separators=(',',':')),encoding='utf8')
        print(trial.name,len(rows),len({tuple(r['team']) for r in rows}),flush=True)
if __name__=='__main__':main()
