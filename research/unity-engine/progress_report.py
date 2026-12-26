"""A selectable progression timeline. All visuals use measured snapshots only."""
from pathlib import Path
import json,sys,hashlib
from campaign_progress import validate,read,digest,check
HERE=Path(__file__).resolve().parent
def simplify(doc):
    q=validate(doc)
    runs=[]
    for section in doc['sessions']:
        for z in section['episodes']:
            # Strip file and save identities from the rendered view.
            fields=('step','initial','fresh','terminal','met','samples','n','event')
            runs.append(dict(session=section['index'],**{k:z[k]for k in fields}))
    return dict(summary=q,runs=runs)
def render(x):
    data=simplify(x)
    template=(HERE/'progress_page.in').read_text(encoding='utf8')
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(',',':'))
    check(not any(y in payload for y in ('<','>','&','@@'))and template.count('@@DATA@@')==1,'content')
    html=template.replace('@@DATA@@',payload)
    check(not any(y in html for y in ('fetch(','http:','https:','src=','<iframe','XMLHttpRequest','localStorage','@@')),'offline')
    return html
def write(source,target):
    info=target.with_suffix('.sources.json')
    check(not target.exists()and not info.exists(),'new destination')
    doc=read(source);s=render(doc)
    with target.open('x',encoding='utf8',newline='\n')as f:f.write(s)
    with info.open('x',encoding='utf8')as f:
        json.dump(dict(report=digest(target),source=digest(source),template=digest(HERE/'progress_page.in'),
             code=digest(Path(__file__)),verifier=digest(HERE/'campaign_progress.py')),f,indent=1)
    print('RENDERED',doc['summary']['plays'],doc['summary']['controls'],digest(target))
if __name__=='__main__':write(*[Path(k)for k in sys.argv[1:3]])
