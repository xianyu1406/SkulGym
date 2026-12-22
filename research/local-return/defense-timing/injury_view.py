"""Build the offline sensitivity browser from verified ordered perturbation costs."""
from pathlib import Path
import json,itertools,math,sys
def check(ok,why):
    if not ok:raise ValueError(why)
def read(p):return json.loads(p.read_bytes())
def render(d,make=False):
    b=read(d/'constraints.json')['summary'];c=read(d/'contact_results.json')
    x=read(d/'curves.json')
    y=read(d/'contact_curves.json')
    payload={};frozen={}
    for case,loss,scope,flag in itertools.product(('uniform','opportunity','choice'),('weighted_nll','brier'),
        ('all','confirmed','onset','post','plus3','either','both','occupied'),(0,1)):
        public='.'.join([case,loss,scope,str(flag)])
        field=case+'_'+loss+'.'+scope
        if scope in ('all','confirmed'):
            field+='.'+('separate_starts' if flag else 'shared')
            ref=b[field];arrays=x[field]
        else:
            field+=('.separate' if flag else '')
            ref=c[field];arrays=y[field]
        def sums(key):
            z=arrays[str(key)]
            check(all(v>0 and math.isfinite(v)for v in z)and len(z)<=ref['n']and z==sorted(z,reverse=True),'sensitivity support')
            return list(itertools.accumulate(z))
        row=dict(n=ref['n'],base=ref['base'],min=ref['min_groups'],neg=sums(-1),pos=sums(1))
        for k,side,sign in [('low','neg',-1),('high','pos',1)]:
            total=row['base']+sign*(row[side][-1]if row[side]else 0)
            check(abs(ref[k]-total)<1e-11,'endpoint consistency')
        payload[public]=row
        frozen[public]=[ref[k]for k in ('base','n','min_groups','low','high')]
    template=(d/'injury_template.html').read_text(encoding='utf8')
    check(template.count('__PAYLOAD__')==1 and len(payload)==96,'template')
    raw=json.dumps(payload,ensure_ascii=True,separators=(',',':'),sort_keys=True,allow_nan=False)
    check('<'not in raw and '>'not in raw,'html embedding')
    body=template.replace('__PAYLOAD__',raw)
    for name,content in [('防御指令和模型排名.html',body),('view_expected.json',json.dumps(frozen,sort_keys=True,indent=1)+'\n')]:
        p=d/name
        if make and not p.exists():p.write_bytes(content.encode())
        check(p.read_bytes()==content.encode(),'visualization changed')
    print('PASS sensitivity page',len(payload),len(body.encode()),flush=True)
if __name__=='__main__':render(Path(__file__).resolve().parent)
