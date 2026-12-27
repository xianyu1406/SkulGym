"""A local, inert view of already verified phase and process observations."""
import json
from pathlib import Path
import sys
from opening_observations import check,compute,read,save,save_table,sha

def render(data):
    stats=compute(data)
    lookups={x['id']:x for x in data['trials']}
    groups=[]
    for name,group in stats['groups'].items():
        ids=[row['id']for row in data['trials']if '/'.join(row[k]for k in ('role','stage','condition'))==name]
        check(group['samples']==len(ids)and ids,'repetition count')
        groups.append(dict(name=name,rows=ids,m=group['medians']))
    compact=dict(groups=groups,values=stats['metrics'],cases={k:dict(reads=v['count'],changed=v['replaced'],
        samples=v['frames'],intervals=v['windows'])for k,v in lookups.items()},
        pairs=stats['pairs'])
    template=Path(__file__).with_name('timing_view.html.in').read_text(encoding='utf8')
    check(template.count('__TIMING__')==1,'page')
    encoded=json.dumps(compact,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    return template.replace('__TIMING__',encoded.replace('<','\\u003c'))
def write_pages(source,directory):
    payload=read(source);stats=compute(payload)
    body=render(payload)
    directory.mkdir()
    f=directory/'dashboard.html'
    with f.open('x',encoding='utf8',newline='\n')as stream:stream.write(body)
    save_table(payload,stats,directory/'timing.csv');save(directory/'summary.json',stats)
    print('PORTABLE',len(stats['metrics']),len(stats['groups']),sha(f))
if __name__=='__main__':write_pages(Path(sys.argv[1]),Path(sys.argv[2]))
