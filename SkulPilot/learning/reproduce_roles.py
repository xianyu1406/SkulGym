"""Optional CPU-only replication. Requires numpy. No client, accounts or network.
Run from the program directory as python -B learning/reproduce_roles.py [--equipment].
"""
import os,sys,json,hashlib,gzip,tempfile,argparse
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
try:import numpy as np
except ImportError:raise SystemExit('此项复训练需要 NumPy。仅运行游戏或 offline.py 不需要 NumPy。')
from role_fit import save
from roles_compare import run
here=Path(__file__).resolve().parent
root=here.parent
F=here/'fixtures';E=root/'研究/证据'
def read(p):return json.loads(p.read_bytes())
def compare(ref,value,path=''):
    if type(ref)in (int,float) and type(value)in (int,float):
        if not np.isclose(float(ref),float(value),atol=.00003,rtol=.00003):raise ValueError((path,ref,value))
    elif isinstance(ref,list)and isinstance(value,list):
        for j,(a,b) in enumerate(zip(ref,value,strict=True)):compare(a,b,path+'/'+str(j))
    elif isinstance(ref,dict)and isinstance(value,dict):
        if set(ref)!=set(value):raise ValueError('字段不同 '+path)
        for k in ref:compare(ref[k],value[k],path+'/'+str(k))
    elif ref!=value:raise ValueError('记录不同 '+path)
def checked(name):
    data=gzip.decompress((F/(name+'.gz')).read_bytes())
    m=read(F/'checks.json')[name]
    if len(data.splitlines())!=m['lines'] or hashlib.sha256(data).hexdigest()!=m['digest']:raise ValueError('样本与登记摘要不一致 '+name)
    return data
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--equipment',action='store_true')
    parser.add_argument('--items-only',action='store_true')
    options=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='skulpilot-')as td:
        scratch=Path(td)
        if not options.items_only:
            checked('samples.jsonl')
            save(F/'samples.jsonl.gz',scratch)
            run(F/'samples.jsonl.gz',scratch/'roles_transfer.json')
            compare(read(here/'RoleReference.json'),read(scratch/'roles.json'))
            compare(read(E/'换头估计交叉验证.json'),read(scratch/'roles_fit.json'))
            compare(read(E/'换头实测窗口对照.json'),read(scratch/'roles_transfer.json'))
            print('换头估计及两种留出检查均与记录相符。',flush=True)
        if options.equipment or options.items_only:
            from attribute_replay import train
            samples=[json.loads(v) for v in checked('equipment.jsonl').splitlines()]
            result=train(samples)
            compare(read(E/'物品名称先验复核.json'),result)
            print('逐种子复算配装特征比较，与记录相符。',flush=True)
if __name__=='__main__':main()
