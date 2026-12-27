from pathlib import Path
import json,sys
from chapter_chain import verify_doc,verify,sha,read

def draw(doc):
    totals=verify_doc(doc)
    verify(len(doc['runs'])in (1,2)and all(q['level']==2 and q['samples'][0]['chapter']=='HardmodeChapter3'
        and q['proof']['wins_before']==2 and q['samples'][0]['clues']==4 and q['summary']['timer_s']>0 for q in doc['runs']),'page scope')
    html=Path(__file__).with_name('climb.in').read_text('utf8')
    data=json.dumps(doc,separators=(',',':'),ensure_ascii=False,sort_keys=True,allow_nan=False).replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e')
    verify(html.count('@@RECORD@@')==1 and not any(t in html for t in ('fetch(','<iframe','<script src','XMLHttpRequest','localStorage')),'self-contained')
    return html.replace('@@RECORD@@',data)
if __name__=='__main__':
    f=Path(sys.argv[2])
    with f.open('x',encoding='utf8',newline='\n')as stream:stream.write(draw(read(Path(sys.argv[1]))))
    print(sha(f))
