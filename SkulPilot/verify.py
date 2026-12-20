"""离线复核一场实战或导出的证据包。仅使用 Python 标准库，不启动游戏。"""
from __future__ import annotations
from pathlib import Path
import sys,hashlib,tempfile,shutil,zipfile,re,json,argparse
from pilot.audit import scan,read,sha
from pilot.options import choose_tech,talents
from pilot.wallet import settle
from pilot.config import RunConfig,mode
import math
ESSENTIAL=('entry.json','plan.json','latest.json','result.json','start.json','end.json','actions.bin','states.jsonl.gz','decisions.jsonl','audit.json','logs/stages.log')
def check_one(folder,*,rejected=False,emit=print):
    audit=scan(folder)
    old=read(folder/'audit.json')
    for key in ('valid','cleared','frames','rooms','source','held_samples','readback','principal_bosses','observations','violations','warnings','credit_event','mirror_credit','rescue_events','rescued','castle_services','rescue_valid','quest','goal_met','permanent_paid','permanent_quotes'):
        if key in old and audit[key]!=old[key]:
            raise ValueError(f'{folder.name} 复核记录不一致 {key}')
    if rejected:
        info=read(folder/'result.json')
        if audit['valid'] or audit['cleared'] or info.get('audited') is not False or info.get('cleared') or info['kind'] not in ('evaluation','play') or not audit['violations']:
            raise ValueError('拒计记录状态有误')
        if set(audit['violations'])-{'principal_boss_order','boss_death_1','boss_death_2','boss_death_3','boss_death_4','boss_death_5','mirror_completion'}:
            raise ValueError('存在额外证据问题 '+str(audit['violations']))
        emit(f"{audit['name']}  原核验未通过。保留为未核验尝试，不计胜场。问题为 "+'、'.join(audit['violations']),flush=True)
        return audit
    if not audit['valid']:raise ValueError(str(audit['violations']))
    mode='普通' if audit['mode']==-1 else '魔镜 '+str(audit['mode'])
    emit(f"{audit['name']}  {mode}  {len(audit['rooms'])} 房间  输入 {audit['frames']} 帧  回读 {audit['readback']}/{audit['held_samples']}  "+
          ('通关' if audit['cleared'] else '指定隐藏目标已完成' if audit.get('goal_met') else f"未通关 ({audit['outcome']})"),flush=True)
    quest=audit.get('quest')or{}
    if quest.get('goal','mirror')!='mirror':
        side='黑暗小骨已击败' if quest.get('dark') else '未确认击败黑暗小骨'
        king='皇帝已击败' if quest.get('emperor') else '未确认击败皇帝'
        result='符合本次目标' if audit.get('goal_met') else '未满足本次目标'
        emit(f"  本局线索 {len(quest.get('clues',[]))}/6  {side}  {king}  {result}",flush=True)
    return audit
def check_series(z,archive,summary,audits,emit=print):
    root='series/'+archive+'/'
    load=lambda name:json.loads(z.read(root+name))
    pin=hashlib.sha256(z.read(root+'registration.json')).hexdigest()
    if pin!=summary['registration'] or pin!=z.read(root+'registration.sha256').decode('ascii').strip():raise ValueError('批次登记摘要不符')
    fixed=load('registration.json');score=load('score.json')
    rows=fixed['rows']
    if fixed['name']!=archive or fixed['kind']!='evaluation' or len({x['id'] for x in rows})!=len(rows) or len({x['seed'] for x in rows})!=len(rows):raise ValueError('批次身份或种子有误')
    from pilot.talent_matrix import validate_modes
    validate_modes(rows,mode(rows[0]['mode'])[0],fixed.get('trait_design','fixed'))
    prior=load('opening-profile.json')
    if prior!=load('profile-at-registration.json') or hashlib.sha256(z.read(root+'profile-at-registration.json')).hexdigest()!=fixed['profile_digest']:raise ValueError('初始档案摘要不符')
    if fixed['policy']!=summary['policy'] or score['policy']!=fixed['policy'] or len(score['rows'])!=len(rows):raise ValueError('批次版本有误')
    wins=0
    for slot,row in zip(score['rows'],rows,strict=True):
        tag=row['id']
        if slot['name']!=tag or tag not in audits:raise ValueError('缺少已登记对局 '+tag)
        audit=audits[tag];directory='runs/'+tag+'/'
        info=json.loads(z.read(directory+'result.json'))
        state=json.loads(z.read(directory+'latest.json'))
        if prior!=json.loads(z.read(directory+'start.json')):raise ValueError('局间余额或装备断链 '+tag)
        if audit['valid']:
            after=settle(prior,state,audit)
            if after!=json.loads(z.read(directory+'end.json')):raise ValueError('结算档案与实战不符 '+tag)
            prior=after
        elif (slot['verified'] or slot['bound'] or slot['cleared'] or audit['cleared'] or
                info.get('audited') or info.get('cleared') or directory+'end.json' in z.namelist()):
            raise ValueError('未通过核验的对局被计入成绩或收支 '+tag)
        dm,_=mode(row['mode'])
        target=RunConfig(difficulty=row['mode'],traits=talents(row['traits'],row['style']),chapter=1,start='castle',skip_story=False,fps=0).payload(row['seed'])
        target['techMask']=choose_tech(row['tech'],dm,row['style'])
        if not (info['files']==fixed['files'] and info['policy']==fixed['policy'] and info['kind']=='evaluation' and info['request']==target and
                info['profile']==fixed['profile'] and info.get('ending','mirror')==row.get('ending','mirror') and not info.get('exclude') and
                all(info[key]==row[key] for key in ['style','risk','motion','avoid','unlocks']) and not info['practice'] and not info['window'] and info['budget']==row['limit']):
            raise ValueError('登记参数与实战不符 '+tag)
        if slot['verified']!=audit['valid'] or slot['bound']!=audit['valid'] or audit['cleared']!=slot['cleared'] or info['trace']!=slot['trace']:raise ValueError('成绩与实战不符 '+tag)
        if (slot['status']!=audit['outcome'] or slot['status']!=info['status'] or bool(slot['mirror_credit'])!=bool(audit['mirror_credit'])
            or slot['room']!=state['room'] or slot['chapter']!=state['chapter'] or slot['kills']!=state['kills'] or slot['boss']!=state['bossKills']
            or slot['revives']!=state['revives'] or abs(slot['hp']-state['hp'])>1e-3):
            raise ValueError('对局摘要与结算不符 '+tag)
        wins+=int(audit['cleared'])
    n=len(rows);threshold=math.ceil(.8*n)
    z95=1.95996398454
    p=wins/n;a=1+z95*z95/n;b=p+z95*z95/(2*n);d=z95*math.sqrt((p*(1-p)+z95*z95/(4*n))/n)
    if (fixed['threshold']!=threshold or not math.isclose(score['fraction'],p) or
        len(score['interval'])!=2 or not all(math.isclose(x,y) for x,y in zip(score['interval'],[(b-d)/a,(b+d)/a])) or
        score['mirror_credits']!=sum(int(bool(x['mirror_credit'])) for x in score['rows'])):
        raise ValueError('登记门槛或统计值不一致')
    if not score['complete'] or score['requested']!=n or score['finished']!=n or wins!=score['wins'] or score['accepted']!=(n>=10 and wins>=threshold and all(s['verified'] and s['bound'] for s in score['rows'])):
        raise ValueError('整组判定不一致')
    label='变动天赋组'if fixed.get('trait_design')=='varied-v1' else '固定天赋组'
    emit(f'{archive}　{label} {wins}/{n} 局胜利，'+('达到登记目标。' if score['accepted'] else '未达到登记目标。'),flush=True)

def check_path(z,profile,summary,audits,emit=print):
    from journey import validate_step,level,title
    if not re.fullmatch('[a-zA-Z0-9_-]{1,70}',profile):raise ValueError('挑战档案名称无效')
    raw=z.read('journeys/'+profile+'.json')
    if hashlib.sha256(raw).hexdigest()!=summary['digest']:raise ValueError('进度记录摘要有误')
    saved=json.loads(raw);rows=saved['steps']
    if saved['profile']!=profile or saved['version']!=1 or not rows or len(rows)!=len({r['run'] for r in rows}):raise ValueError('逐级记录有误')
    current=level(rows)
    if saved['next']!=current or summary['next']!=current:raise ValueError('逐级进度有误')
    wallet=saved['opening']
    for step in rows:
        name=step['run']
        if name not in audits:raise ValueError('缺少逐级对局 '+name)
        info=lambda key:json.loads(z.read('runs/'+name+'/'+key+'.json'))
        if wallet!=info('start'):raise ValueError('逐级余额或解锁断链 '+name)
        audit=audits[name]
        if validate_step(info('result'),audit,profile,step['difficulty'])!=step:raise ValueError('逐级回执不一致 '+name)
        if not audit['valid']:
            if step['success'] or step['verified'] or 'runs/'+name+'/end.json' in z.namelist():
                raise ValueError('拒计尝试不能带来进度或收支 '+name)
            continue
        wallet=settle(wallet,info('latest'),audit)
        if wallet!=info('end'):raise ValueError('逐级收支不符 '+name)
    if saved['end']!=wallet:raise ValueError('末次逐级档案有误')
    emit(f'{profile}　逐级挑战复核 {len(rows)} 局，已过 {current+1} 关。' +('全程已通过。' if current==11 else '下一关为'+title(current)+'。'),flush=True)

def verify_growth(z,profile,lineage,audits,emit):
    from pilot.career import review_opening
    if not re.fullmatch('[a-zA-Z0-9_-]{1,70}',profile):raise ValueError('独立档名称错误')
    order=lineage['order']
    if not order or len(set(order))!=len(order):raise ValueError('成长试次缺失或重复')
    wallet=dict(previous=None,darkQuartz=0,unlocked=[]);clears=[]
    for key in order:
        if key not in audits:raise ValueError('缺少成长试次 '+key)
        read_one=lambda kind:json.loads(z.read('runs/'+key+'/'+kind+'.json'))
        info=read_one('result');before=read_one('start');proof=audits[key]
        if not proof['valid'] or info.get('before_profile')!=wallet or info['profile']!=profile or info['kind']!='play' or info.get('practice'):
            raise ValueError('成长尝试或初始账户断链 '+key)
        if info.get('career',{}).get('type')!='earned' or not review_opening(info,before):
            raise ValueError('天赋开支不一致 '+key)
        wallet=settle(before,read_one('latest'),proof)
        if wallet!=read_one('end') or wallet.get('previous')!=key:raise ValueError('成长档结算不符 '+key)
        if proof.get('cleared'):clears.append(proof['mode'])
    if wallet!=lineage['final']:raise ValueError('末局存档不一致')
    friends=wallet.get('rescued',0).bit_count()
    emit(f"{profile}　从零复核 {len(order)} 局，救回 {friends}/4 名伙伴，累计天赋支出 {wallet['development']['spent']:,} 魔石，装备 {len(wallet['unlocked'])} 件，结余 {wallet['darkQuartz']:,}。",flush=True)


def archive(file,chosen=(),*,emit=print,progress=None):
    # Never extract paths supplied by a zip. Reconstruct only fixed log names, and
    # read controller files as hashes. This program never loads an archived module.
    root=Path(__file__).resolve().parent
    base=root.parents[1]/'work' if root.parent.name=='outputs' else root/'local-work'
    base.mkdir(exist_ok=True,parents=True)
    out={}
    with zipfile.ZipFile(file) as z:
        manifest=json.loads(z.read('manifest.json'))
        if manifest.get('version') not in (1,2):raise ValueError('未知证据包格式')
        companions={}
        if manifest['version']==2:
            # Open only content-addressed traces in the fixed sibling folder.
            # No name or path from a manifest can select a different file.
            loc=Path(file).resolve().parent/'轨迹'
            if not loc.is_dir() or loc.resolve()!=loc or loc.is_symlink() or getattr(loc,'is_junction',lambda:False)():
                raise ValueError('分档索引旁缺少原始轨迹目录。请保留整份分档实战文件夹。')
            for tag,body in manifest['runs'].items():
                key=body.get('files',{}).get('states.jsonl.gz')
                if not re.fullmatch(r'[a-zA-Z0-9_-]{1,70}',tag) or not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):
                    raise ValueError('分档原始记录索引有误')
                q=loc/(key+'.jsonl.gz')
                if not q.is_file() or q.resolve()!=q or q.is_symlink():raise ValueError('缺少分档轨迹 '+tag)
                member='runs/'+tag+'/states.jsonl.gz'
                if member in z.namelist():raise ValueError('分档记录重复')
                companions[member]=q
        def reader(member):
            return companions[member].open('rb') if member in companions else z.open(member)
        if len(set(z.namelist()))!=len(z.namelist()):raise ValueError('重复文件名')
        checks={}
        def digest(member):
            if member not in checks:
                with reader(member) as stream:checks[member]=hashlib.file_digest(stream,'sha256').hexdigest()
            return checks[member]
        if chosen and not set(chosen)<=set(manifest['runs']):raise ValueError('没有这些对局记录')
        total=len(set(chosen)) if chosen else len(manifest['runs'])
        for name,details in manifest['runs'].items():
            if chosen and name not in chosen:continue
            if progress:progress(len(out),total,name)
            if not re.fullmatch('[a-zA-Z0-9_-]{1,70}',name):raise ValueError(name)
            prefix='runs/'+name+'/'
            rejected=bool(details.get('rejected'))
            essential=[q for q in ESSENTIAL if not (rejected and q=='end.json')]
            if not set(essential)<=set(details['files']):raise ValueError('清单缺少必要记录 '+name)
            if rejected and ('end.json' in details['files'] or prefix+'end.json' in z.namelist()):raise ValueError('拒计对局存在结算文件')
            for rel,expected in details['files'].items():
                if digest(prefix+rel)!=expected:raise ValueError(name+'/'+rel+' 校验未通过')
            with tempfile.TemporaryDirectory(dir=base,prefix='check-') as tmp:
                root=Path(tmp)/name
                (root/'logs').mkdir(parents=True)
                for rel in essential:
                    with reader(prefix+rel) as src,(root/rel).open('xb') as dst:shutil.copyfileobj(src,dst)
                plan=read(root/'plan.json')
                if name!=plan['name'] or plan['policy']!=details['controller']:raise ValueError('版本标识不一致')
                for rel,expected in plan['files'].items():
                    member='controllers/'+plan['policy']+'/'+rel.replace('\\','/')
                    if digest(member)!=expected:raise ValueError('控制器文件不一致 '+rel)
                audit=check_one(root,rejected=rejected,emit=emit)
                if rejected and audit['violations']!=details.get('violations'):raise ValueError('拒计原因与原记录不一致')
                if audit['cleared']!=details['cleared']:raise ValueError('结果不一致')
                out[name]=audit
        if not chosen:
            for tag,group in manifest.get('series',{}).items():
                if group['kind']=='evaluation':check_series(z,tag,group,out,emit)
            for tag,journey in manifest.get('journeys',{}).items():check_path(z,tag,journey,out,emit)
            for profile,growth in manifest.get('growth',{}).items():verify_growth(z,profile,growth,out,emit)
    if progress:progress(len(out),total,'')
    note='请按各难度的完整固定批次分别解读，不能合并推算单一难度胜率。' if manifest['version']==2 else '整个压缩包包含挑选的开发样本，不能据此推算胜率。'
    if manifest.get('development'):note='成长样本和非计分对照不用于推算整体胜率。'
    emit(f'已对照 {len(out)} 局原始记录，核验有效 {sum(int(a["valid"]) for a in out.values())} 局，确认通关 {sum(int(a["cleared"]) for a in out.values())} 局。'+note)
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path,nargs='?',default=Path(__file__).resolve().parent.parent/'实战证据.zip')
    p.add_argument('--only',nargs='*',default=())
    a=p.parse_args()
    if a.file.is_dir():
        check_one(a.file)
    else:archive(a.file,a.only)
if __name__=='__main__':main()

