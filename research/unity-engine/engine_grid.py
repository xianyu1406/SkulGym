"""No AI or per-frame world scan. Each profile uses a fixed original game tape.
Crossovers act only on the Unity job worker count with identical indicators.
"""
from engine_run import *
from capacity import survey,needed_disk
def schedule(tag,until,config='one',cases=('hero','tree')):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    src=e/'work/layerbase01.json';reference=read(src)
    profiles={x['case']:x for x in reference['fixtures']}
    build='candidate01';sig=sha(d/'builds'/build/'bin/SkulGym.dll')
    must(reference['versions']=={build:sig}and reference['design']==sha(e/'基准/design02.json')and
         time.time()<until<=time.time()+86400,'pinned meter')
    extras=dict(LAB_BOOT='off',LAB_CALLBACKS='1',LAB_CLOCK='wall',LAB_DETAIL='1',LAB_INDEX='off',LAB_QUERY='off',
        LAB_RANDOM='1',LAB_BODY='1',PILOT_DECISION_LOG='no')
    runs=[];blocks=[]
    arms={'one':(0,1),'pair':(1,2),'four':(1,4),'eight':(1,8)}
    for j,c in enumerate(cases):
        q=profiles[c];f=e/'实验'/q['source']/'slot01/actions.bin';n=6000 if c=='tree'else q['requested']
        must(q['tape']==sha(f)and f.stat().st_size>=n*4 and read(f.parent.parent/'manifest.json')['case']==read(e/'基准/design02.json')['cases'][c],'tape and initial state')
        a,b=arms[config]
        if j%2:a,b=b,a
        blocks.append(dict(case=c,source=q['source'],sha=sha(f),frames=n))
        for n_workers in (a,b,b,a):
            name=slug('%s_%02d_%s'%(tag,len(runs),c));must(not(e/'实验'/name).exists(),'fresh observation')
            runs.append([name,'--case',c,'--mode','engine','--threads',str(n_workers),'--frames',str(n),'--batch','960','--build',build,'--extra',json.dumps(extras,separators=(',',':')),'--tape','@runs/'+q['source']+'/slot01/actions.bin'])
    check=survey(d,e,10,.35);xs=[q['facts']for q in check['readings']]
    g=Guard()
    must(check['ceiling']>=1 and len({t['page_total']for t in xs})==1 and min(t['available']for t in xs)>=g.commit+g.instance+1408 and
         min(t['free']for t in xs)>=g.ram+g.instance+1408 and max(t['cpu']for t in xs)<55,'stable reserve')
    must(not any((p.info['name']or'').casefold()=='skul.exe'for p in psutil.process_iter(['name']))and
       sha(envroot('SKUL_REGISTER')/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop'],'isolated lease')
    data=dict(driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),issued=stamp(),until=until,
        runner=sha(here/'suite.py'),protocol=sha(Path(__file__)),source=sha(src),actor=build,workers=arms[config],extra=extras,screen=check,
        blocks=blocks,versions=reference['versions'],design=reference['design'],jobs=runs,controller=sha(e/'基准/controller.json'),
        purpose='Same executable, full steps, batch size, fixed inputs, seed, clock, native callbacks, RNG and verification. No online strategy. Only compare identical completed active state and physical step windows. Keep all attempts.')
    save(e/'work'/(slug(tag)+'.json'),data)
    print('REGISTERED',len(runs),cases,arms[config])
if __name__=='__main__':schedule(sys.argv[1],float(sys.argv[2]),sys.argv[3],sys.argv[4:])
