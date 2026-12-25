"""Calibrate the cost of learning on freshly emitted samples without deploying weights."""
from trials import request
from scratch_check import validate
from scratch import independently_check,recording_root
from engine_run import *
from time_review import table
from contact_review import proof

def plan(key,build,chosen,until,rows=None,learner_batch=512):
    must(0<learner_batch<=3072 and 'LAB_WARM'not in chosen,'per process outputs only')
    key=slug(key);build=slug(build)
    raw=dict(LAB_CALLBACKS='1',LAB_RANDOM='1',LAB_DETAIL='0')
    variants=[(0,'sync',raw),(1,'sync',{**chosen,**raw}),(1,'overlap',{**chosen,**raw})]
    jobs=[]
    for i,(case,ticks)in enumerate(rows or [('tree',7200),('combat',24000),('mirror',36000)]):
        for j in ((k+i)%3 for k in range(3)):
            workers,mode,config=variants[j]
            jobs.append(['scratch',f'{key}_{i}_{j}',case,str(ticks),build,str(workers),mode,json.dumps(config,separators=(',',':')),str(learner_batch)])
    request(key,jobs,until,'Finite real sample consumption. Same optimizer and batch in three arms: original scheduling and synchronous consumer, candidate synchronous and candidate overlapped. No policy writeback or win-rate evaluation.')

def review(key,tag):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    work=e/'work';spec=read(work/(slug(key)+'.json'))
    must(read(work/(key+'-receipts')/'schedule.json')['schedule']==sha(work/(key+'.json')),'registration')
    data=[];arms={}
    for job in spec['entries']:
        name=slug(job[1]);p=e/'实验'/name;slot=p/'slot01'
        stamped=read(work/(key+'-receipts')/(name+'.json'))
        must(stamped['code']==0 and all(sha(p/k)==v for k,v in stamped['hashes'].items()),'receipt')
        s=read(p/'manifest.json');v=read(p/'micro.json')
        q=validate(p)
        expected=s['options']['extra']
        for k,val in json.loads(job[7]).items():must(expected[k]==val,'runtime option')
        must(q['mode']==job[6] and v['batch']==int(job[8]),'learner conditions')
        must(proof(slot)['complete'],'callback')
        checks={k:table(slot/f'{k}-000.tsv')for k in ('sentinel','query-outcome','worker')}
        must(not any(r.get('faults',0) for r in checks.values()),'query drift')
        independently_check(recording_root(slot,expected)/'experience.f32',d/'stage9b/models/forecast.json',v)
        arm=int(name.rsplit('_',1)[1]);a=arms.setdefault(arm,dict(rows=0,inputs=0,eligible=0,updates=0,seconds=0.,cpu=0.,extract=0.,optimizer=0.,drain=0.))
        a['rows']+=1;a['inputs']+=q['frames'];a['eligible']+=q['eligible'];a['updates']+=q['updates'];a['seconds']+=q['end_to_end']
        a['cpu']+=q['cpu'];a['extract']+=q['extraction'];a['optimizer']+=q['optimizer'];a['drain']+=q['wait']
        q.update(arm=arm,guards=checks,episode=v['terminal'],batch=v['batch'],initial=v['initial'],final=v['scratch_hash'],sources=v['source_hash'])
        data.append(q)
        print(name,q['frames'],q['eligible'],q['updates'],round(q['controlled'],1),round(q['processed'],2))
    for i,a in sorted(arms.items()):
        a.update(inputs_per_second=a['inputs']/a['seconds'],samples_per_second=a['eligible']/a['seconds'])
        print('pooled',i,round(a['inputs_per_second'],1),round(a['samples_per_second'],1))
    folder=e/'核验'/slug(tag);folder.mkdir()
    save(folder/'updates.json',data)
    save(folder/'totals.json',dict(arms=arms,registry=sha(work/(key+'.json')),analysis=sha(Path(__file__))))
    print('PASS materialized optimizer checks',len(data))
if __name__=='__main__':review(*sys.argv[1:3])
