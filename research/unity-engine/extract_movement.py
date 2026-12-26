"""Read-only extraction for existing native campaign outputs."""
from movement_windows import *
import struct,gzip,hashlib,sys
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def observe(a):
    log=a/'states.jsonl.gz';commands=a/'actions.bin'
    end=json.loads((a/'episode.json').read_bytes())['end']['frame']
    raw=commands.read_bytes()
    check(len(raw)==end*4,'input length')
    keys=[v for v, in struct.iter_unpack('<I',raw)]
    check(all(k<1<<18 and k&3!=3 and k&12!=12 for k in keys),'mask')
    marks=[];stats=dict(rows=0,sampled=0,unsampled=0,unsampled_changes=0,unmatched=0,
       interaction_intent=0,interaction_sent=0,ignored_load=0,max_interval=0)
    masks=Counter();contexts=Counter()
    with gzip.open(log,'rb')as f:
        for line in f:
            s=json.loads(line);i=s['frame'];stats['rows']+=1
            check(0<=i<end and (not marks or i>marks[-1].tick),'time')
            if marks:stats['max_interval']=max(stats['max_interval'],i-marks[-1].tick)
            reason=(s['why']or'').split(' ')[0]
            ok=i>0 and s['sampled']==(1<<18)-1
            if i:
                prior=keys[i-1]
                if ok:
                    stats['sampled']+=1
                    stats['unmatched']+=int(prior!=s['held'])
                else:
                    stats['unsampled']+=1;stats['unsampled_changes']+=int(prior!=s['held'])
                    masks[(s['sampled'],prior,s['held'])]+=1
                    if s['blocked']and not s['map']and reason=='loading':stats['ignored_load']+=1
            if reason=='use':
                stats['interaction_intent']+=1
                stats['interaction_sent']+=int(bool(keys[i]&2048))
                contexts[(s['why'].split(' ')+[''])[1]]+=1
            state=tuple(s[k]for k in ('kills','bossKills','damage','taken','gold','bones','darkQuartz','quartz','rescued',
                       'clues','skull','nextSkull','essence','stage','path','node','chapter'))+(tuple(s['items']),tuple(s['traits']))
            valid=bool(ok and keys[i-1]==s['held']and s['map']and not s['blocked']and not s['dialogue']and not s['sensorError'])
            marks.append(Point(i,(s['footX'],s['footY']),state,valid,s['enemyCount']>0,bool(s['interacting']),
                        s['map'],s['room'],reason,s['taken']))
    check(marks and marks[0].tick==0,'opening')
    results=[detect(marks,keys,n)for n in PROFILES]
    return dict(actions=digest(commands),journal=digest(log),controls=end,observations=stats,contexts=dict(contexts),
        not_polled=[[*k,n]for k,n in sorted(masks.items())],results=results)
def measure(plan,dirs):
    x=dict(schema='route-diagnostics/v1',plan=digest(plan),sensor=digest(Path(__file__)),rules=digest(Path(__file__).with_name('movement_windows.py')),
        runs=[observe(a)for a in dirs],scope='Sparse endpoints, full planned controls. Flagged movement can be useful. Not evidence of a controller defect on its own. Active enemies and interaction focus describe the sampled times only. Exact time of damage within a gap is not observed.')
    verify(x)
    return x
if __name__=='__main__':
    x=measure(Path(sys.argv[2]),[Path(q)for q in sys.argv[3:]])
    with Path(sys.argv[1]).open('x',encoding='utf8',newline='\n')as h:json.dump(x,h,ensure_ascii=False,indent=1,sort_keys=True,allow_nan=False);h.write('\n')
    print(verify(x))
