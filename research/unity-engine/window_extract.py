"""Export time-indexed differences only. Do not promote unqualified or missing windows."""
from engine_run import *
from window_example import summarize
def extract(first,path,out):
    e=envroot('SKUL_EVIDENCE');source=e/'核验'/(slug(first)+'.json');f=e/'核验'/(slug(path)+'.json')
    a=read(source);b=read(f);values=[]
    must(b['source']==sha(source),'input identity')
    keys=sorted(b['cases'])
    for k in keys:
        row=a['cases'][k];data=b['cases'][k]['curve'];prior=None;series=[]
        must(all(v['accepted']for v in row['windows'].values())and len(data)==180,'all horizons must pass')
        for i,line in enumerate(data,1):
            must(line['after']==i,'chronology')
            running=[line[s]for s in ('avoided','hp','gross')]
            if running!=prior:series.append([i,*running]);prior=running
        values.append(series)
    doc=dict(horizon=180,primary=a['primary'],checkpoints=[12,24,60,180],runs=values,
      columns=['controls since issue','omitted taken minus retained taken','retained minus omitted HP change','retained minus omitted gross progress'],
      scope='Three matched interventions out of twelve screened starting conditions, five observed events. Repeated controls are not independent trials. Piecewise constant cumulative differences. No inference regarding new games, credit for individual attacks, end rewards or policy quality.',
      origin=sha(f),generator=sha(Path(__file__)))
    proof=summarize(doc)
    for h,q in proof['summary'].items():
        for i,k in enumerate(keys):
            x=a['cases'][k]['windows'][h]['results']
            must(list(q['paired'][i])==[x[n]for n in ('avoided','hp','gross')],'aggregate changed')
    save(here/'data'/(slug(out)+'.json'),doc);print('PAIRED',len(keys),proof['first_positive_gross'])
if __name__=='__main__':extract(*sys.argv[1:4])
