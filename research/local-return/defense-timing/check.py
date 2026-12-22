"""Public replay of clock identities and score-perturbation envelopes. No game launch."""
import unittest,math,sys,subprocess,json,itertools
from pathlib import Path
from injury_view import render
def load(p):return json.loads(p.read_bytes())
def require(ok,msg):
    if not ok:raise ValueError(msg)
def run(d):
    suite=unittest.TestLoader().loadTestsFromNames(['test_linked_core','test_defense_clock'])
    require(suite.countTestCases()==20,'unit test discovery')
    if not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful():raise RuntimeError('tests')
    for curve,meta in [('curves.json','constraints.json'),('contact_curves.json','contact_results.json')]:
        estimates=load(d/meta)
        if 'summary'in estimates:estimates=estimates['summary']
        data=load(d/curve)
        require(data.keys()==estimates.keys(),'score profiles')
        for k,q in data.items():
            record=estimates[k];gap=record['base']
            for sign,which in ((1,'high'),(-1,'low')):
                weights=q[str(sign)]
                require(all(v>0 and math.isfinite(v)for v in weights)and sorted(weights,reverse=True)==weights,'cost order')
                require(len(weights)<=record['n']and abs(gap+sign*math.fsum(weights)-record[which])<1e-10,'support')
            values=q['1'if gap<0 else'-1']
            first=next((i for i,s in enumerate(itertools.accumulate(values),1)if s>=abs(gap)-1e-12),None)
            require(record['min_groups']==first,'minimum group count')
        print('PASS',len(data),'score envelopes')
    panel=load(d/'observations.json')
    require({int(t)for t in panel}=={5,7,8},'three exploratory starts')
    for k,entry in panel.items():
        past=entry['legacy'];n=entry['records']
        require(entry['starts']==1 and n==11 and entry['outcomes']=={'death':11},'nested conditions')
        require(past['protected']+past.get('paid',0)==past['projected']<=past['followed']<=past['executed'],'action sets')
        for which,q in entry['later'].items():
            require(sum(q['states'].values())==past['protected'] and sum(q['after'].values())==q['states']['hit'],'competing observations')
        require(sum(entry['reverse'].values())==entry['injuries'] and math.isclose(sum(entry['amount'].values()),entry['gross']),'injury sets')
        for bucket,v in entry['exposure'].items():
            require(v['hits']==entry['reverse'].get(bucket,0),'event clock')
            if v['ticks']:require(math.isclose(v['hits']*1000/v['ticks'],v['rate_pooled']),'time at risk')
    count=lambda fn:sum(fn(v) for v in panel.values())
    require(count(lambda v:v['legacy']['protected'])==1373 and count(lambda v:v['legacy']['projected'])==1374,'short horizon')
    require(count(lambda v:v['later']['first48']['states']['hit'])==128 and count(lambda v:v['market']['market'])==3,'later outcome')
    require(count(lambda v:v['injuries'])==1104 and count(lambda v:v['reverse']['not_ready'])==690,'reverse clock')
    print('PASS 3 initial states, 33 policy attempts and 1,104 recorded injury increments')
    render(d)
    subprocess.run(['node',str(d/'injury_view.cjs')],cwd=d,check=True)
if __name__=='__main__':run(Path(__file__).resolve().parent)
