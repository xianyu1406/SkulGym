"""Prepare an isolated controller fork for one additional, strictly bounded engine slot.
All game files, shared lab programs, existing controllers and guard floors remain intact.
"""
from engine_run import *

def single(text,before,after):
    must(text.count(before)==1,'version mismatch: '+before)
    return text.replace(before,after)
def translate(name,s):
    if name=='prepare_lab.py':return single(s,'1<=n<=8,','1<=n<=9,')
    if name=='capacity.py':return single(s,'not 1<=max_slots<=8:', 'not 1<=max_slots<=9:')
    if name=='engine_run.py':
        s=single(s,'headroom=ceiling(self.guard,a,8,','headroom=ceiling(self.guard,a,max(8,self.capacity),')
        s=single(s,'0<opt.slots<=8 and 1<=opt.timeout<=7200','0<opt.slots<=9 and 1<=opt.timeout<=7200')
        return single(s,'def validate_options(opt):','''def validate_options(opt):
    if opt.slots==9:
        must(opt.mode=="engine" and opt.threads==1 and opt.repeats==1 and opt.frames==6000 and
             opt.case=="tree" and opt.build=="pureclock26" and bool(opt.tape) and
             psutil.cpu_count(logical=False)>=13 and opt.extra.get("LAB_CALLBACKS")=="1" and
             opt.extra.get("PILOT_DECISION_LOG")=="no","qualified nine-client scope")''')
    if name=='wide_clients.py':
        s=single(s,"1<=r['slots']<=8 and","1<=r['slots']<=9 and")
        s=single(s,'type(q)is int and 1<=q<=8 for q in widths','type(q)is int and 1<=q<=9 for q in widths')
        return single(s,'    profiles=[]','''    if max(widths)==9:
        must(psutil.cpu_count(logical=False)>=13 and v['signature']['case']=='tree'and v['signature']['build']=='pureclock26','engine scope')
        test=read(e/'核验/phase_eight26_report.json')
        must('phase_eight26_report'in parents and test['approved_for_comparison']and
             any(q['comparable']and q['slots']==8 and q['metrics']['groups']>=2 and q['signature']==v['signature']for q in test['groups']),'two qualified staged octets')
    profiles=[]''')
    return s
def build(dest):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    folder=d/'temp'/slug(dest)
    must(folder.resolve()==folder and folder.is_relative_to(d/'temp')and folder!=here and not folder.exists(),'separate destination')
    folder.mkdir();rows={};changed=[]
    for p in sorted(here.glob('*.py')):
        if p.name.startswith('test_'):continue
        k=p.name;q=folder/k;v=translate(k,p.read_text(encoding='utf-8-sig'));compile(v,k,'exec')
        if v==p.read_text(encoding='utf-8-sig'):shutil.copyfile(p,q)
        else:q.write_text(v,encoding='utf8',newline='\n');changed.append(k)
        rows[k]=[sha(p),sha(q)]
    profile=here/'research-profile.json';shutil.copyfile(profile,folder/profile.name)
    rows[profile.name]=[sha(profile),sha(folder/profile.name)]
    must(set(changed)=={'engine_run.py','capacity.py','wide_clients.py','prepare_lab.py'},'targets')
    for k in ('resources.py','early_warning.py','intake_alignment.py','wide_budget.py','engine_bench.py'):
        must(rows[k][0]==rows[k][1],'resource code')
    save(folder/'fork.json',dict(generator=sha(Path(__file__)),source=rows,changed=changed))
    print('ISOLATED',folder.name,len(rows),changed)
def ninth(lane_key):
    from prepare_lab import make_lane
    from capacity import survey,ceiling
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');f=here/'fork.json'
    must(here.parent==d/'temp' and here.resolve()==here and sha(Path(__file__))==read(f)['generator']and
        all(sha(here/k)==v[1]for k,v in read(f)['source'].items()),'fork')
    must(not any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name']))and
        all(not (p/'STOP').exists()for p in (d,e,envroot('SKUL_REGISTER'))),'idle')
    witness=read(e/'核验/eight_original26_report.json')
    must(witness['approved_for_comparison']and witness['groups'][0]['slots']==8 and psutil.cpu_count(logical=False)>=13,'previous range')
    check=survey(d,e,5,.3);must(check['ceiling']>=1,'host');target=d/'instances/9'
    must(not target.exists()and target.resolve()==target and target.is_relative_to(d/'instances'),'unused')
    make_lane(d,e,9);info=read(target/'prepared.json');src=read(e/'基准/installation.json')
    for k,(stamp0,link)in info['files'].items():
        path=target/'Skul'/k
        must(path.resolve()==path and path.is_relative_to(target)and path.samefile(d/'content'/k)==link and
              path.stat().st_mtime_ns==stamp0 and path.stat().st_size==src['files'][k]['n'],'replica verify')
    shared=sum(x[1]for x in info['files'].values())
    must(len(info['files'])==len(src['files'])and not list((target/'Skul/BepInEx/plugins').iterdir()),'empty')
    save(e/'核验'/(slug(lane_key)+'.json'),dict(at=stamp(),survey=check,code=sha(f),baseline=sha(e/'基准/installation.json'),
      sample=sha(e/'核验/eight_original26_report.json'),manifest=sha(target/'prepared.json'),files=len(info['files']),links=shared))
    print('READY',9,len(info['files']),shared)
if __name__=='__main__':
    if sys.argv[1]=='build':build(sys.argv[2])
    elif sys.argv[1]=='ninth':ninth(sys.argv[2])
    else:raise ValueError('mode')
