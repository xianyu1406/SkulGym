"""Local report manifest. Keep raw data, build archives and private game profiles on the research host."""
from engine_run import *
from verify_stage import local,verify,digest
def generate(token,driver,cache,integrity,book,portable,extra):
    e=envroot('SKUL_EVIDENCE')
    must(token.isdigit()and portable.isdigit()and book.endswith('.html'),'report identifiers')
    version=read(e/'基准'/slug(driver)/'manifest.json')
    repo=subprocess.check_output(['git','rev-parse','HEAD'],cwd=here).decode().strip()
    must(repo==version['git_base']and not subprocess.check_output(['git','status','--porcelain','--','.'],cwd=here),'sealed revision')
    index=e/'阶段证据索引.json'
    reader=e/'核验阶段结果.py'
    must(not index.exists(),'preserve existing index')
    if not reader.exists():
        with reader.open('xb')as f:f.write((here/'verify_stage.py').read_bytes())
    must(digest(reader)==version['files']['tools/verify_stage.py'],'sealed checker')
    snap='snapshot'+token;meta=book[:-5]+'.sources.json';info=read(local(e,meta))
    package='复用/跨游戏输入和时钟核验-'+portable+'.zip';proof='核验/portable'+portable+'.json'
    source='核验/'+integrity+'.json'
    items={reader.name,book,meta,'阶段结论与复现.md','本机运行与停止.md','skul_lab.py','基准/controller.json','基准/installation.json',
        '基准/design02.json','基准/'+driver+'/manifest.json','基准/'+driver+'/local-only.zip',package,proof,source,
        '成本/'+snap+'/summary.json','成本/'+snap+'/attempts.csv','核验/closure'+token+'.json','核验/link'+token+'.json',
        '核验/delivery'+token+'/verification.json','核验/delivery'+token+'/per-episode.json','核验/delivery'+token+'/coverage.json',
        '核验/rollup'+token+'.json','核验/increment'+token+'.json',*info['data'],*extra}
    items.update(p.relative_to(e).as_posix()for p in (e/'方法').glob('*.md'))
    files={k:dict(sha256=digest(local(e,k)),bytes=local(e,k).stat().st_size)for k in sorted(items)}
    must(files['基准/'+driver+'/local-only.zip']['sha256']==version['archive'],'source archive identity')
    payload=dict(version=1,token=token,commit=repo,driver=driver,snapshot=snap,report=book,integrity=source,
                 reader=reader.name,package=package,package_proof=proof,cache=slug(cache),files=files)
    draft=e/('stage-index-review-'+uuid.uuid4().hex+'.json')
    save(draft,payload);q=verify(draft)
    draft.rename(index)
    must(verify(index)==q,'published index')
    print('CONFIRMED',q)
def deep(out):
    from streaming_delivery import Gate
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    budget=Gate(e,d);budget.ensure()
    q=verify(e/'阶段证据索引.json',True,budget.ensure)
    save(e/'核验'/(slug(out)+'.json'),dict(verified=q,resources=budget.status(),code=sha(here/'verify_stage.py'),at=stamp()))
    print('VERIFIED STAGE',q,budget.status())
if __name__=='__main__':deep(sys.argv[1])
