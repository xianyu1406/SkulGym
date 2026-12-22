"""Independent timing streams on first-chapter engine fixtures never used to tune clock handling.

The seeds were used in the earlier worker study. This is not a new tasks/seed
generalization experiment, and does not consume the reserved combined panel.
"""
from clock_edges import *
def prepare(key,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(time.time()<until<=time.time()+86400,'window')
    jobs=[];sources={}
    for j in range(17,21):
        ref=f'rec_reserve{j:02d}';tag=slug(f'{key}_{j:02d}')
        location=e/'实验'/ref
        base=read(location/'manifest.json');case=base['options']['case']
        path=location/'slot01/actions.bin'
        must(read(location/'safety.json')['no_clients']and path.stat().st_size>=1680*4,'inputs')
        flags=dict(LAB_CLOCK='native',LAB_CALLBACKS='1',LAB_PACE='60',LAB_NO_CAPTURE='1',LAB_SETTLE_AT='60'if j%2 else '0',LAB_RANDOM='1')
        jobs.append([tag,'--mode','full','--build','phased01','--case',case,'--frames','1680','--batch','420','--threads','1',
            '--tape','@runs/'+ref+'/slot01/actions.bin','--extra',json.dumps(flags,separators=(',',':'))])
        sources[tag]=dict(origin=ref,sha=sha(path))
    save(e/'work'/(slug(key)+'.json'),dict(jobs=jobs,controls=sources,issued=stamp(),until=until,
           design=sha(e/'基准/design02.json'),driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
           code=sha(Path(__file__)),versions={k:sha(d/'builds'/k/'bin/SkulGym.dll')for k in ('phased01','edge01')},
           scheme=sha(here/'clock_edges.py'),objective='Minimize fixed-count disagreement against the native clock recording with both timing inputs. Full native exposure and actual state divergence reported separately.',
           purpose='Four new wall time recordings on other first-chapter scripts. All eligible traces enter the identical four-cell timing test once, no replacements or tuning.'))
    print('FROZEN external clock design',key,len(jobs))
def next_stage(key,tag,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    q=read(e/'work'/(slug(key)+'.json'));reasons={};keep=[]
    must(q['scheme']==sha(here/'clock_edges.py')and q['versions']['edge01']==sha(d/'builds/edge01/bin/SkulGym.dll'),'frozen clock method')
    for job in q['jobs']:
        name=job[0];control=q['controls'][name]
        path=e/'实验'/control['origin']/'slot01/actions.bin'
        t=Trace(e/'实验'/name/'slot01')
        must(sha(path)==control['sha'],'source tape drift');tapetest(t,path)
        try:
            encode_intervals(t)
            must(t.num==1680,'early end')
            hold=int(t.spec['options']['extra']['LAB_SETTLE_AT'])
            must(t('engineSeconds')[hold]==t('engineSeconds')[hold+1],'no transition event')
        except RuntimeError as exc:
            reasons[name]=str(exc);continue
        keep.append(name)
    save(e/'核验'/(slug(tag)+'-admission.json'),dict(all=len(q['jobs']),retained=keep,excluded=reasons,version=q['scheme']))
    must(keep,'no compatible clock recordings')
    record(tag,'edge01',keep,until,repeat=1)
