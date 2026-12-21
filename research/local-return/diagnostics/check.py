"""Run the public verification suite offline. No games or personal records are required."""
import json,sys,subprocess,hashlib,shutil,os,re
from pathlib import Path
repo=Path(__file__).resolve().parent
def check(flag,reason):
    if not flag:raise ValueError(reason)
def test():
    check(__debug__,'run without -O')
    for folder in ('lineage','reach','variance'):
        root=repo/folder
        manifest=json.loads((root/'核验清单.json').read_bytes())
        for key,expected in manifest['files'].items():
            f=root/key
            check(f.resolve().is_relative_to(root)and hashlib.sha256(f.read_bytes()).hexdigest()==expected,'file mismatch '+key)
        for cmd in manifest['commands']:
            check(cmd[0]in manifest['files']and cmd[0].endswith('.py'),'entry')
            subprocess.run([sys.executable,'-B',*cmd],cwd=root,check=True)
    if shutil.which('node'):
        subprocess.run(['node','reach_check.cjs','到达与击败.html','coverage.json'],cwd=repo/'reach',check=True)
    root=repo/'decisions'
    subprocess.run([sys.executable,'-B','test_decision_evidence.py'],cwd=root,check=True)
    sys.path[:0]=[str(root),str(repo.parent/'methods'),str(repo.parent/'replication')]
    from outcome_sensitivity import tests
    from object_prefix import tests as check_entities
    tests();check_entities()
    import onset
    onset.tests()
    from skul_evidence import decode
    check(decode(33)==['left','dash']and decode(-1)is None and decode(0)==[],'action map')
    from action_funnel import describe,aggregate
    from decision_evidence import evaluate
    from test_decision_evidence import example
    event=example()
    event.update(branch='guard',adapter={'attack_opening':True,'would_veto':False},prior_option=['basic'],
                 stages=[dict(name='sent',command=['brace'])])
    event['effects']=[dict(metric=k,horizon=d,unit='points',status='observed',value=value)
        for k,d,value in [('gross_harm',12,0),('gross_output',60,3)]]
    r=describe([event],evaluate([event]),[True])
    check(r['count']['conflict_response']==1 and r['follow']['confirmed']['output']==3,'event attribution')
    fd=repo/'channels'
    for key in ('Exchange.cs','SkillChoice.cs'):
        meta=json.loads((fd/'channel_protocol.json').read_bytes())
        check(hashlib.sha256((repo.parent/'baseline/src'/key).read_bytes()).hexdigest()==meta['files'][key],'controller member')
    doc=json.loads((fd/'通道统计.json').read_bytes())
    check(doc['summary']['direct_evaluable']==139 and doc['conditional']['uniform']['risk_branch_lost']==16,'scope')
    sys.path.insert(0,str(fd))
    import channel_analysis
    channel_analysis.tests()
    print('PASS portable diagnostics, lineage, coverage, timing, missing outcomes and decisions')
if __name__=='__main__':test()
