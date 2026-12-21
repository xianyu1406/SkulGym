"""Read back a trial using the game stage log, sparse observations and per-frame inputs."""
from __future__ import annotations
from collections import Counter
import hashlib,itertools,gzip,json,re,struct,sys
from pathlib import Path
def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))
def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def stages(folder):
    out=[]
    for f in sorted((folder/'logs').glob('*.log')):
        with f.open(encoding='utf8',errors='replace') as stream:
            for line in stream:
                m=re.search(r'\[Load Stage\]\s+(\w+), stage (\d+) index (\d+), nodeIndex (\d+)',line)
                if m:out.append([m[1],*map(int,m.groups()[1:])])
    return out
def group_number(ch):
    m=re.fullmatch(r'(?:Hardmode)?Chapter(\d+)',ch or '')
    return int(m[1]) if m else 0
def chain(values):
    return [n for n,_ in itertools.groupby(values) if n]
def scan(folder,info=None,*,check_files=True):
    folder=Path(folder)
    if info is None:info=read(folder/'result.json')
    entry=read(folder/'entry.json')
    plan=read(folder/'plan.json')
    req=plan['request']
    final=read(folder/'latest.json')
    violations=[]
    warnings=[]
    def need(ok,code):
        if not ok and code not in violations:violations.append(code)
    trace=folder/'states.jsonl.gz'
    binary=folder/'actions.bin'
    data=binary.read_bytes()
    frames=len(data)//4

    need(len(data)%4==0 and frames==final['frame']==info.get('inputs'),'input_length')
    for mask, in struct.iter_unpack('<i',data):
        if mask<0 or mask>=1<<18 or mask&3==3 or mask&12==12:
            need(False,'invalid_key');break
    if check_files:
        need(sha(trace)==info['trace'] and sha(binary)==info['actions'],'trace_digest')
        if 'decisions' in info:need(sha(folder/'decisions.jsonl')==info['decisions'],'decision_digest')
    sig=hashlib.sha256(json.dumps(plan['files'],sort_keys=True).encode()).hexdigest()
    need(sig==info['policy']==plan['policy'] and info['files']==plan['files'] and info['request']==req,'policy_binding')
    need(info['isolated'] and all(info['safety'].get(k) for k in ('save_unchanged','game_exited','removed')),'protection')
    need(info.get('version')=='v1.09.02.3a3','version')
    need(entry.get('seed')==req['seed'],'seed_readback')
    need(entry['frame']==0 and entry['room']==1 and not entry['items'] and not entry['kills'] and not entry['bossKills'] and entry['gold']==0 and entry['revives']==0 and entry['hp']==entry['maxHp']==100+5*req['traits'][5],'neutral_start')
    need(len(req['traits'])==12 and all(type(level)==int and 0<=level<=(10 if i%4<2 else 2) for i,level in enumerate(req['traits'])),'trait_range')
    dm=req['difficulty'];prefix='Hardmode' if dm>=0 else ''
    need(not req['rookie'] and -1<=dm<=10,'mode')
    if not plan['practice']:
        need(not req['skipStory'] or plan['kind']!='evaluation','evaluation_story')
        need(req['start']==0 and req['chapter'] in (0,1) and req['clues']==0,'natural_start')
        need(entry['chapter']==prefix+('Castle' if req['chapter']==0 else 'Chapter1'),'start_chapter')
    if dm>=0:
        need(entry['clearedLevel']==req['clearedThrough'] and req['clearedThrough']>=dm-1,'prior_difficulty')
        if req.get('techMask',-1)!=-1:
            by_name={r.split('|')[2]:1<<int(r.split('|')[1]) for r in entry['techTable']}
            need(sum(by_name.get(n,0) for n in (entry['tech'] or []))==req['techMask'],'tech_readback')
    before=read(folder/'start.json')
    need(entry['darkQuartz']==before['darkQuartz'] and set(entry.get('unlocked') or [])==set(before['unlocked']),'wallet_start')
    if info.get('carry_wins'):
        need(info.get('carry_wins')==plan.get('carry_wins') and 'development'in before,'career_wins_binding')
        if dm>=0:need(req['wins']==max(req['clearedThrough']+1,before.get('mirror_wins',0)) and entry.get('wins')==req['wins'],'career_win_count')
    if 'career' in info or 'development'in before:
        from pilot.career import review_opening
        need(review_opening(info,before) and all(info.get(k)==plan.get(k) for k in ('before_profile','career','collection','target_gear')),'career_opening')
    seen_offers={};bought=set(before.get('unlocked',[]));payments={}
    track=info.get('unlocks') in ('collect','targets') or 'development'in before
    from pilot.goals import Quest
    quest=Quest(entry)
    need(plan.get('ending','mirror')==info.get('ending','mirror'),'ending_binding')
    history=before.get('rescued',0);saved=history;rescue_events=[];available_castle=0
    social='rescued'in entry or bool(history)
    enabled=sorted(set(entry.get('availablePacks')or [])) if info.get('mythology')=='auto' else []
    if enabled:need(plan.get('mythology')=='auto' and info.get('unlocks')=='collect','pack_scope')
    if social:need(type(history)is int and 0<=history<=15 and entry.get('rescued')==history and entry.get('freedHere')==0,'rescue_entry')
    chapters=[];rooms=[];deaths=[];counts=[];skulls=set();tech_changes=[]
    observed=0;matches=0;held_samples=0;last_frame=-1;last_room=None;bosses=[]
    credited=None;mode_complete=False
    def add(s):
        nonlocal observed,matches,held_samples,last_frame,last_room,credited,saved,available_castle
        f=s['frame']
        need(f>=last_frame and f<=frames,'frame_sequence')
        if last_frame>=0:need(f-last_frame<=62,'sparse_gap')
        last_frame=f
        need(s['difficulty']==dm and not s['rookie'] and s['traits']==req['traits'],'difficulty_or_talents')
        if track:
            for offer,price,currency in zip(s.get('stock')or[],s.get('prices')or[],s.get('currency')or[]):
                if not offer or price<=0 or currency!='DarkQuartz':continue
                row=offer.split('|')
                if len(row)>=5 and row[0] in ('Weapon','Item','Quintessence'):
                    item=row[0]+'|'+row[1]
                    seen_offers[item]=price
            for item in s.get('unlocked') or []:
                if item in bought:continue
                bought.add(item)
                if item in seen_offers:payments[item]=seen_offers[item]
        if social:
            count=s.get('rescued',-1);flags=s.get('freedHere',-1)
            need(type(count)is int and 0<=count<=15 and not (saved&~count) and flags==(count&~history),'rescue_readback')
            if s['chapter'] in ('Castle','HardmodeCastle'):available_castle|=s.get('castleServices',0)
            if count!=saved:
                need(dm==-1 and 1<=group_number(s['chapter'])<=4 and f>0 and (count&~saved) in (1,2,4,8),'rescue_origin')
                rescue_events.append(dict(mask=count&~saved,frame=f,room=s['room'],map=s['map'],chapter=s['chapter']))
                saved=count
        quest.sample(s)
        if s.get('sensorError'):need(False,'sensor_error')
        if s['skull']:skulls.add(s['skull'])
        if s['bossKills'] and (not counts or counts[-1][1]!=s['bossKills']):counts.append([f,s['bossKills'],s['chapter']])
        if s.get('deaths'):
            for event in s['deaths']:
                if [f,s['chapter'],event] not in deaths:deaths.append([f,s['chapter'],event])
        if set(s.get('tech') or [])!=set(entry.get('tech') or []):
            if not tech_changes or tech_changes[-1][1]!=s['tech']:tech_changes.append([f,s['tech']])
        ch=group_number(s['chapter'])
        if (dm>=0 and credited is None and ch>=5 and s.get('clearedLevel',-1)>=dm and s.get('wins',0)>entry.get('wins',0)):
            credited=dict(frame=f,chapter=s['chapter'],level=s['clearedLevel'],wins=s['wins'])
        if ch and (not chapters or ch!=chapters[-1]):chapters.append(ch)
        key=(s['room'],s['chapter'],s['map'])
        if last_room is None or s['room']!=last_room:
            rooms.append([f,*key,s['hp'],s['kills']])
            last_room=s['room']
        if f>0 and s.get('sampled',0)!=0:
            held_samples+=1
            action=struct.unpack_from('<i',data,4*(f-1))[0]
            if s['held']==action:matches+=1
        observed+=1
    with gzip.open(trace,'rt',encoding='utf8') as stream:
        for line in stream:add(json.loads(line))
    add(final)
    need(rooms and [r[1] for r in rooms]==list(range(1,final['room']+1)),'room_sequence')
    native=stages(folder)
    stage_path=chain(group_number(row[0]) for row in native)
    if not plan['practice']:
        need(chapters==list(range(1,len(chapters)+1)),'chapter_sequence')
        observed_path=chain(group_number(r[2]) for r in rooms)
        need(observed_path==list(range(1,len(observed_path)+1)),'entered_chapter_order')
        for n in chapters[1:]:
            need(any(group_number(c)==n-1 for _,_,c in counts),'chapter_without_clear_'+str(n-1))
        if native:
            need(stage_path==list(range(1,len(stage_path)+1)),'stage_sequence')
            if stage_path!=chapters:warnings.append('load_in_progress')
            for n in stage_path[1:]:
                previous=[r[1] for r in native if group_number(r[0])==n-1]
                if n<=5:need(len(previous)>=2,'missing_stages_'+str(n-1))
        else:warnings.append('no_native_stage_log')
    if held_samples and held_samples!=matches:warnings.append('button_readback')
    if tech_changes:warnings.append('technology_changed')
    need(final['frame']==info.get('last',{}).get('frame') and final['outcome']==info.get('last',{}).get('outcome'),'terminal_copy')
    # Count a chapter once even if several phases fire boss events. Secondary
    # components (hands, crystals, etc.) cannot replace the principal boss.
    expected=['Yggdrasil','AwakenLeiana','Chimera','Pope','FirstDarkHero' if dm>=0 else 'FirstHero3']
    for chapter,key in enumerate(expected,1):
        match=next((row for row in deaths if group_number(row[1])==chapter and row[2].startswith('Boss|'+key+'|')),None)
        if match:bosses.append(dict(chapter=chapter,name=key,frame=match[0]))
    complete_path=chapters[:5]==[1,2,3,4,5] and stage_path[:5]==[1,2,3,4,5]
    named_bosses=len(bosses)==5 and all(a['frame']<b['frame'] for a,b in zip(bosses,bosses[1:]))
    body_confirmed=complete_path and named_bosses and held_samples>0 and held_samples==matches and not tech_changes and not plan['practice']
    if info['status']=='victory':
        need(final['outcome']=='victory' and final.get('resultSource') in ['UI.GameResult.ShowEndingResult','UI.EndingGameResult.Show'],'ending_event')
        need(final['hp']>0,'alive')
        need(final['bossKills']>=5,'boss_receipts')
        need(complete_path,'full_route')
        need(named_bosses,'principal_boss_order')
        for c in range(1,6):
            need(any(group_number(r[1])==c and r[2].startswith('Boss|') for r in deaths),'boss_death_'+str(c))
        need(held_samples>0 and held_samples==matches,'action_readback')
        need(not tech_changes,'tech_changed')
        need(len(rooms)>=5 and frames>0,'empty_chain')
        if dm>=0:
            need(credited is not None and named_bosses and credited['frame']>=bosses[-1]['frame'],'mirror_completion')
        else:
            need(final.get('normalFlag',False),'normal_completion')
    if info['status']=='death':need(final['outcome']=='death','death_event')
    cleared=not violations and info['status']=='victory' and not plan['practice']
    mirror_credit=bool(not violations and body_confirmed and credited and credited['frame']>=bosses[-1]['frame'])
    mode_complete=mirror_credit if dm>=0 else cleared
    facts=quest.receipt(info.get('ending','mirror'),mirror_credit,cleared,not violations)
    if info['status']=='dark_goal':
        need(facts['goal']=='dark' and facts['goal_met'] and final.get('hp',0)>0 and final.get('stop'),'hidden_receipt')
    if violations:
        cleared=mode_complete=mirror_credit=False
        facts=quest.receipt(info.get('ending','mirror'),False,False,False)
    return dict(name=plan['name'],policy=plan['policy'],valid=not violations,cleared=cleared,mode=dm,
        chapters=chapters,native=native,rooms=rooms,kill_events=deaths,counter=counts,skulls=sorted(skulls),
        observations=observed,readback=matches,held_samples=held_samples,frames=frames,violations=violations,warnings=warnings,
        principal_bosses=bosses,credit_event=credited,mirror_credit=mirror_credit,mode_complete=mode_complete,
        carry_wins=info.get('carry_wins',False),available_packs=enabled,received_packs=sorted((bought-set(before.get('unlocked',[])))&set(enabled)),
        tracking_collection=track,permanent_quotes=sorted(seen_offers),permanent_paid=sum(payments.values()),
        quest=facts,goal_met=facts['goal_met'],
        rescue_valid=social and not any(x.startswith('rescue_')for x in violations),rescued=saved,rescue_events=rescue_events,castle_services=available_castle,
        tech_changes=tech_changes,outcome=info['status'],source=final.get('resultSource'),ending_hp=final['hp'])
if __name__=='__main__':
    for arg in sys.argv[1:]:
        a=scan(Path(arg))
        print(json.dumps({k:a[k] for k in ('name','valid','cleared','chapters','counter','violations','warnings','readback','held_samples')},ensure_ascii=False))
