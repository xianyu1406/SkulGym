"""Assemble a private app directory using local files only. No save import."""
import hashlib, os, json, shutil, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT.parents[1]/'work' if ROOT.parent.name=='outputs' else ROOT/'local-work'
# A series keeps a read-only controller snapshot under work/series/<name>/controller.
if ROOT.name=='controller' and ROOT.parents[1].name=='series' and (ROOT.parent/'registration.json').is_file():
    WORK=ROOT.parents[2]
SOURCE=Path(os.environ.get('SKUL_SOURCE',r'D:\SteamLibrary\steamapps\common\Skul')).resolve()
HOME=WORK/'instance'/'Skul'
PARTS=('BepInEx/core','2020.3.34','MonoBleedingEdge','Skul_Data','Skul.exe','UnityPlayer.dll','UnityCrashHandler64.exe','doorstop_config.ini','winhttp.dll','mythology_pack.dat')
def sha(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
def prepare():
    from pilot.client import ASSEMBLY, running
    if running():raise RuntimeError('检测到其他小骨客户端，保护存档，未启动。')
    if SOURCE==HOME.resolve() or SOURCE in HOME.resolve().parents or HOME.resolve() in SOURCE.parents:
        raise ValueError('游戏与沙箱路径重叠')
    if sha(SOURCE/'Skul_Data/Managed/Assembly-CSharp.dll')!=ASSEMBLY:
        raise ValueError('请使用已适配的 20492693 版本')
    if not (SOURCE/'BepInEx/core/BepInEx.dll').exists():
        raise ValueError('找不到已适配的 BepInEx 5。')
    manifest=HOME.parent/'sandbox.json'
    def valid(f):
        return f.exists() and f.is_file() and not f.is_symlink()
    for d in (WORK,HOME.parent,HOME):
        if d.is_symlink() or (hasattr(d, 'is_junction') and d.is_junction()):raise ValueError(d)
        d.mkdir(exist_ok=True,parents=True)
    plugins=HOME/'BepInEx/plugins'
    plugins.mkdir(exist_ok=True,parents=True)
    if any(plugins.iterdir()):raise RuntimeError('隔离目录中存在其他插件或未结束的实例。')
    if manifest.exists():
        m=json.loads(manifest.read_text(encoding='utf8'))
        if m.get('source')==str(SOURCE) and all(valid(HOME/n) and (HOME/n).stat().st_size==p[0] and (HOME/n).stat().st_mtime_ns==p[1] for n,p in m['files'].items()):
            return HOME
    if shutil.disk_usage(WORK).free<2700000000 and not manifest.exists():raise OSError('副本需要约 2.1 GB，建议预留 3 GB')
    files={}
    for k in PARTS:
        src=SOURCE/k
        if not src.exists():raise FileNotFoundError(k)
        for path in src.rglob('*') if src.is_dir() else [src]:
            if not path.is_file():continue
            rel=path.relative_to(SOURCE)
            dst=HOME/rel
            if not dst.resolve().is_relative_to(HOME.resolve()):raise ValueError(str(rel))
            dst.parent.mkdir(exist_ok=True,parents=True)
            if not dst.exists():shutil.copyfile(path,dst)
            digest=sha(path)
            if digest!=sha(dst):raise IOError('副本与原始文件不一致 '+str(rel))
            files[str(rel)]=[dst.stat().st_size,dst.stat().st_mtime_ns,digest]
    cfg=HOME/'BepInEx/config/BepInEx.cfg'
    cfg.parent.mkdir(exist_ok=True,parents=True)
    cfg.write_text((SOURCE/'BepInEx/config/BepInEx.cfg').read_text(encoding='utf-8-sig').replace('Enabled = true','Enabled = false'),encoding='utf8')
    manifest.write_text(json.dumps(dict(source=str(SOURCE),files=files),ensure_ascii=False),encoding='utf8')
    return HOME
if __name__=='__main__':
    print(prepare())
