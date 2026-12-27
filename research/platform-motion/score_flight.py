"""Contact forecasts conditional on a recorded control tape, not an online policy."""
import argparse,csv,io,json,hashlib,statistics,subprocess
from pathlib import Path

def sha(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def summarize(rows):
 r={'count':len(rows)}
 if not rows:return r
 r.update(expected_success=sum(u['end']=='hit'for u in rows),bumps=sum(u['ceiling']for u in rows))
 for s in ('raw','fit'):
  land=[x for x in rows if x[s+'Floor']>=0]
  same=[x for x in land if x[s+'Floor']==x['observed']]
  r[s]=dict(predicted_land=len(land),correct_floor=len(same),
    detected_ceilings=sum(x[s+'Bump'] and x['ceiling'] for x in rows),
    false_ceilings=sum(x[s+'Bump'] and not x['ceiling'] for x in rows),
    exact_touch_tick=sum(x[s+'Age']==x['age'] for x in same),
    abs_frames=statistics.mean(abs(x[s+'Age']-x['age'])for x in same) if same else None,
    abs_x=statistics.mean(abs(x[s+'X']-x['landX'])for x in same) if same else None)
 return r

def score(exe,folder,contacts):
 j=json.loads(contacts.read_bytes())
 assert all(sha(folder/name)==v for name,v in j['files'].items())
 raw=subprocess.run([str(exe.resolve()),str(folder.resolve())],capture_output=True,check=True).stdout.decode('utf-8')
 runs=list(csv.DictReader(io.StringIO(raw),delimiter='\t'))
 by={int(z['tick']):z for z in runs}
 assert len(by)==len(runs)
 rows=[]
 for c in j['contacts']:
  z=by.get(c["tick"])
  if not z or c['end'] not in ('hit','intermediate','returned'):continue
  assert int(z['room'])==c['room'] and int(z['version'])==c['version']
  v={k:(float(a)if k.endswith("X") else int(a))for k,a in z.items()if k.startswith(('raw','fit'))}
  rows.append(dict(**c,**v))
 clean=[z for z in rows if not z["other_input"] and not z["switched"]]
 return dict(program=sha(exe),scorer=sha(Path(__file__)),run=j['tag'],contacts=sha(contacts),attempts=len(j['contacts']),forecasts=len(by),
   known=summarize(rows),clean=summarize(clean),by_op={k:summarize([z for z in clean if z["op"]==k])for k in sorted(set(v['op'] for v in rows))},rows=rows)

if __name__=="__main__":
 p=argparse.ArgumentParser(description=__doc__)
 for name in ['exe','folder','contacts','output']:p.add_argument(name,type=Path)
 a=p.parse_args();r=score(a.exe,a.folder,a.contacts)
 with a.output.open('x',encoding='utf8')as f:json.dump(r,f,indent=1,sort_keys=True,allow_nan=False)
 print(r['run'],r['attempts'],r['forecasts'],r['known'],r['clean'])
