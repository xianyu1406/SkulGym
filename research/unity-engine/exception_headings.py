"""Conservative second pass over raw Unity logs. Keep the earlier colon-only counts unchanged."""
import argparse,collections,csv,json,re,struct
from pathlib import Path
from exception_trace import scan,notifications,align,digest,read,require,signature

def expanded(lines):
    earlier=scan(lines)
    found=[];seen=set()
    for i,v in enumerate(lines):
        hit=re.fullmatch(r'([\w.]*Exception)(:.*)?',v.rstrip())
        if not hit:continue
        heading=hit.group(2) is not None
        calls=[];wrapper=[]
        for z in lines[i+1:i+14]:
            t=z.strip()
            if not t.startswith('at '):break
            if t.startswith('at (wrapper managed-to-native) '):
                wrapper.append(t.split(') ',1)[1].split('(')[0]);continue
            if t.startswith('at (wrapper '):
                calls.append(t[3:].split(' [')[0][:180]);continue
            name=signature(t)
            if name:calls.append(name)
        # A plain line without a following stack could also be unstructured output.
        if not heading and not (calls or wrapper):continue
        seen.add(i+1)
        found.append(dict(line=i+1,method=calls[0]if calls else '',kind=hit.group(1),
            wrapped=wrapper[:2],stack=calls[:4],plain=not heading))
    require(all(e['line']in seen for e in earlier['records']),'lost an earlier observation')
    return dict(old=len(earlier['records']),total=len(found),added=sum(r['plain']for r in found),records=found)

def inspect(p):
    root=p.parent.parent
    report=expanded(p.read_text('utf8',errors='replace').splitlines())
    require(report['old']+report['added']==report['total'],'accounting')
    timeline=None
    if (root/'events.tsv').is_file()or(root/'events.count').is_file():
        buttons=root/'actions.bin'
        mask=[v[0]for v in struct.iter_unpack('<I',buttons.read_bytes())]
        require(len(mask)==read(root/'episode.json')['end']['frame'],'input coverage')
        observed=notifications(root,mask)
        audit=align(report['records'],observed['events'])
        aligned=bool(audit['identical']and not observed['missed'])
        timeline=dict(verified=aligned,tape=digest(buttons),transcript=observed['payload'],counters=observed['header'],
            missed=observed['missed'],callbacks=len(observed['events']),paired=audit['matched']if aligned else [],
            absent=audit['absent'],additional=audit['additional'],unresolved=audit['unmatched'])
    return dict(**report,original=digest(p),timeline=timeline)

def study(root,labels):
    rows=[]
    require(labels and len(set(labels))==len(labels),'selected attempts')
    for tag in labels:
        require(tag.replace('_','').isascii()and tag.replace('_','').isalnum(),'tag')
        folder=root/tag
        logs=sorted(folder.glob('*/logs/player-*.log'))
        require(logs,'missing process log')
        for f in logs:
            rows.append(dict(tag=tag,phase=f.parent.parent.name,path=f.relative_to(root).as_posix(),**inspect(f)))
    return dict(files=rows,code=digest(Path(__file__)),parser=digest(Path(__file__).with_name('exception_trace.py')),
       scope='Anchored exception declarations with colon, or a plain declaration followed by a managed stack. Callback phases require complete ordered matching.')
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('root',type=Path);a.add_argument('output',type=Path);a.add_argument('labels',nargs='+')
    args=a.parse_args()
    doc=study(args.root,args.labels)
    with args.output.open('x',encoding='utf8')as f:json.dump(doc,f,ensure_ascii=False,sort_keys=True,indent=1)
    for r in doc['files']:
        if r['phase'].startswith('play-'):
            t=r['timeline'];stages=collections.Counter(q['callback']['phase']for q in t['paired'])if t else {}
            print(r['tag'],r['old'],r['total'],t['verified']if t else None,dict(stages))
