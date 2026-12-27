"""Offline intervention screen conditioned on observed position and targets."""
import argparse,collections,csv,json,io,gzip,statistics,subprocess,hashlib
from pathlib import Path
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def scan(folder):
    with gzip.open(folder/'states.jsonl.gz','rb')as f:states=list(map(json.loads,f))
    moves=folder/'steering.tsv'
    old=states[0];j=1
    yield [0,old['room'],0,old['taken']]
    stride=collections.defaultdict(lambda:collections.deque(maxlen=19))
    prior=None
    with moves.open(encoding='utf8')as f:
        for m in csv.DictReader(f,delimiter='\t'):
            t=int(m['tick'])
            while j<len(states)and states[j]['frame']<=t:old=states[j];j+=1
            key=m['head']
            if prior and t==int(prior['tick'])+1 and m['room']==prior['room'] and key==prior['head']:
                dx=abs(float(m['x'])-float(prior['x']))
                if int(prior['mask'])in (1,2) and m['ground']==prior['ground']=='1' and .04<dx<.17:stride[key].append(dx)
            prior=m
            if not m['why'].startswith('potion ')or m['requested']!='1' or m['focused']!='0' or int(m['visible']):continue
            if not old['cleared']or int(m['room'])!=old['room']:continue
            x,y=float(m['goalX']),float(m['goalY'])
            alternatives=[];offer=None
            for i,name in enumerate(old['objectNames']):
                a,b,present,usable,popup,exit=old['objects'][6*i:6*i+6]
                a+=old['x'];b+=old['y']
                if exit:
                    alternatives.extend([a,b]);continue
                item=old['stock'][i] or ''
                if present and usable and not popup and not old['prices'][i]and abs(a-x)<.35 and abs(b-y)<.35 and item.startswith('Heal|'):
                    offer=old['objectIds'][i],int(item.split('|')[1])
            if not offer or not alternatives:continue
            ident,gain=offer
            effective=min(gain,old['maxHp']-float(m['shownHp']))
            if effective<=0:continue
            yield [t,m['room'],ident,m['damageTaken'],m['x'],m['y'],x,y,m['width'],m['height'],effective,
                   statistics.median(stride[key])if len(stride[key])>=3 else 5/60,*alternatives]

def analyze(program,folder):
    records=list(scan(folder))
    text=''.join('\t'.join(map(str,row))+'\n'for row in records)
    proc=subprocess.run([str(program.resolve())],input=text,encoding='utf8',capture_output=True,check=True)
    phases=[]
    for x in csv.DictReader(io.StringIO(proc.stdout),delimiter='\t'):
        t=int(x['tick'])
        if not phases or t-phases[-1]['end']>1 or x['goal']!=phases[-1]['goal']:
            phases.append(dict(start=t,end=t,room=int(x["room"]),goal=x["goal"],gain=float(x["gain"]),
                 detour=float(x["detour"]),price=float(x["price"]),exposure=float(x["exposure"]),first={}))
        phase=phases[-1];phase['end']=t
        for k in ['clock','barrier','both']:
            if x[k]=='1':phase['first'].setdefault(k,t)
    return dict(id=folder.parent.name,phases=phases,data=hashlib.sha256(text.encode()).hexdigest(),
                input={k:sha(folder/k)for k in ['steering.tsv','states.jsonl.gz']})
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('program',type=Path);p.add_argument('output',type=Path);p.add_argument('runs',nargs='+',type=Path)
    a=p.parse_args();data=[analyze(a.program,f)for f in a.runs]
    result=dict(source=sha(Path(__file__)),program=sha(a.program),runs=data,
      scope='Recorded inputs. Rate uses all elapsed controls. Only the first changed action of an episode is on its observed prefix.')
    with a.output.open('x',encoding='utf8')as g:json.dump(result,g,indent=1,sort_keys=True,allow_nan=False)
    for r in data:
        print(r['id'],[(z['room'],z['start'],z['end'],z['gain'],round(z['price'],2),z['first']) for z in r['phases'] if z['end']-z['start']>=24])
