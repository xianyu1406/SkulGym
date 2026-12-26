"""Prepare a restricted, isolated nine-client validation of one measured scenario.
Reuse the existing private replicas, all safety checks and stricter startup margin.
"""
from higher_runtime import single,translate
from engine_run import *

def edit(name,src):
    if name in ('capacity.py','engine_run.py'):
        return translate(name,src)
    if name!='wide_clients.py':return src
    src=single(src,"1<=r['slots']<=8 and","1<=r['slots']<=9 and")
    src=single(src,"1<=q<=8 for q in widths","1<=q<=9 for q in widths")
    src=single(src,"r['case']in ('hero','tree')and r['placement']=='os'",
        "r['case']=='tree' and r['placement']=='group'and r['build']=='pureclock26'and r['threads']==1 and r['frames']==6000")
    src=single(src,"m['placement']=='os'","m['placement']==r['placement']=='group'")
    src=single(src,"sorted(read(slot/'placement.json')['actual'])==s['topology']['allowed']",
      "sorted(read(slot/'placement.json')['actual'])==cpus(s['topology'],'group',j)")
    src=single(src,"    return Guard(**expect['guard']),expect['extra'],expect['ready_ceiling']",'''    from cache_ninth import sealed
    sealed()
    must(v['floor']==2752 and v['computation']==sha(here/'cache_bounds.py')and
         v['engine']==s['engine']and v['guard']==sha(here/'resources.py') and
         all(v['counts'][str(i)]>=2 for i in range(1,9)) and len(v['samples'])>=72,'envelope support')
    must(len(s['topology']['cores'])==16 and len(s['topology']['cache'])==2,'processor')
    return Guard(**expect['guard']),max(v['floor'],expect['extra']),expect['ready_ceiling']''')
    return single(src,'    profiles=[]','''    gate8=read(e/'核验/cache8_confirm26_check.json')
    must(gate8['accepted'] and gate8['width']==8 and gate8['placement']=='group','prior eight-way verification')
    if max(widths)==9:
        last=read(e/'核验/cache_staged8_26_report.json')
        must('cache_staged8_26_report'in parents and last['approved_for_comparison']and
             any(t['slots']==8 and t['metrics']['groups']>=2 and t['signature']==v['signature']
                 and t['comparable']for t in last['groups']),'two controlled octets')
    profiles=[]''')

def stage(key):
    d=envroot('SKUL_LAB');tmp=d/'temp'/slug(key)
    must(tmp.parent==d/'temp'and tmp.resolve()==tmp and not tmp.exists(),'unused copy')
    tmp.mkdir();entries={};changed=[]
    for file in [*sorted(here.glob('*.py')), here/'research-profile.json']:
        if file.name.startswith('test_'):continue
        dest=tmp/file.name;text=file.read_text('utf-8-sig');new=edit(file.name,text)
        if new==text:shutil.copyfile(file,dest)
        else:
            changed.append(file.name);compile(new,file.name,'exec');dest.write_text(new,encoding='utf8',newline='\n')
        entries[file.name]=[sha(file),sha(dest)]
    must(set(changed)=={'wide_clients.py','capacity.py','engine_run.py'},'declared delta')
    for k in ('resources.py','early_warning.py','intake_alignment.py','real_capacity.py','wide_budget.py','engine_bench.py','cache_bounds.py'):
        must(entries[k][0]==entries[k][1],'unchanged guard and analysis')
    save(tmp/'sealed.json',dict(source=entries,changed=changed,generator=sha(Path(__file__))))
    print('PREPARED',tmp.name,len(entries),changed)

def sealed():
    root=envroot('SKUL_LAB');m=here/'sealed.json';v=read(m)
    must(here.resolve()==here and here.parent==root/'temp'and v['generator']==sha(Path(__file__))and
         all(sha(here/k)==value[1]for k,value in v['source'].items())and
         {q.name for q in here.glob('*.py')}=={k for k in v['source'] if k.endswith('.py')},'code copy')
    return sha(m)

def propose(name,profile,level,until):
    from wide_clients import schedule
    from capacity import survey,needed_disk
    from real_capacity import allowance
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    identity=sealed();q=read(e/'核验'/(slug(profile)+'.json'))
    must(q['signature']['case']=='tree'and q['signature']['placement']=='group'and
        q['signature']['frames']==6000 and q['signature']['threads']==1 and q['floor']==2752,'one load')
    groups={'8':[8,8],'9':[9],'contrast':[7,9,8,8,9,7]}[level]
    must((level=='8')==(name=='cache_staged8_26'),'sequential 8 first')
    parent=['cache6_confirm26_report','cache7_confirm26_report','cache8_confirm26_report']
    if level!='8':parent.append('cache_staged8_26_report')
    if level=='contrast':
        test=read(e/'核验/cache_staged9_26_report.json')
        must(test['approved_for_comparison']and test['groups'][0]['slots']==9,'single ninth')
        parent.append('cache_staged9_26_report')
    cfg=q['turnover'];guard=Guard(**cfg['guard']);n=max(groups)
    must(not any((x.info['name']or'').lower()=='skul.exe'for x in psutil.process_iter(['name'])),'user or ongoing process')
    info=survey(d,e,12,.4,guard)
    logs=[r['facts']for r in info['readings']];extra=max(q['floor'],cfg['extra'])
    tests=[allowance(guard,x,[],n,extra,needed_disk(6000,960,1,1),e.drive[0])for x in logs]
    ok=(not any(r['causes']for r in tests)and min(min(r['ram_margin'],r['commit_margin'])for r in tests)>=256 and
       len({x['page_total']for x in logs})==1 and max(x['available']for x in logs)-min(x['available']for x in logs)<=384)
    save(e/'work'/(slug(name)+'-survey-'+uuid.uuid4().hex[:8]+'.json'),dict(observations=logs,limits=tests,allowed=ok,
        generator=identity,request=groups,at=stamp(),extra=extra,guard=cfg['guard']))
    if not ok:
        print('HELD',n,tests[-1]);return
    print('ADMITTED FOR LIVE RECHECK',n,tests[-1])
    schedule(name,groups,profile,until,parent)

if __name__=='__main__':
    if sys.argv[1]=='stage':stage(sys.argv[2])
    else:propose(sys.argv[2],sys.argv[3],sys.argv[4],float(sys.argv[5]))
