"""A single independently reproducible case of the paired experiment."""
import argparse, json, sys, os, re, hashlib, math
from pathlib import Path
from . import sandbox
from .wallet import read_wallet
from .config import CAPS
from .invest import legal
from .options import choose_tech
ARMS=('full','no-neural','no-time','no-dodge')
MASK={k:v for k,v in zip(ARMS,[7,6,5,3])}
FIELDS=('inputs','risk_passes','sequence_passes','route_passes','time_scans','dashes','defensive_dashes','combat_frames',
        'free_frames','direction_changes','free_changes','moving_frames','stuck_frames','longest_hold','attack_inputs')
def require(ok,message):
    if not ok:raise ValueError(message)
def load(path):
    return json.loads(Path(path).read_bytes())
def calls(s,arm):
    require(s['variant']==arm and s['treatmentFlags']==MASK[arm], 'wrong condition loaded in the game')
    t=dict(zip(FIELDS,s['runTelemetry'],strict=True))
    require(t['inputs']==s['frame'],'frame count')
    if arm=='no-neural':require(t['risk_passes']==t['sequence_passes']==t['route_passes']==0,'network was active')
    if arm=='no-time':require(t['sequence_passes']==t['time_scans']==s['guardChoices']==s['anticipationActions']==s['delayAdjustments']==0,'clock was active')
    if arm=='no-dodge':require(t['defensive_dashes']==s['guardChoices']==s['defenseMoves']==s['anticipationActions']==s['fieldFrames']==s['repositions']==0,'defensive controller was active')
    return t
def receipt(directory,case,arm):
    d=Path(directory);out=load(d/'result.json');start=load(d/'entry.json');s=load(d/'latest.json');audit=load(d/'audit.json')
    req=out['request']
    require(out['ablation']==arm and audit['policy']==out['policy'],'version')
    require(req['difficulty']==case['difficulty'] and req['seed']==case['seed']==start['seed'] and s['difficulty']==case['difficulty'],'wrong level or seed')
    require(out['before_profile']==case['wallet']==load(d/'start.json'),'wallet mismatch')
    require(req['techMask']==case['tech']and len(start.get('tech')or[])==case['tech'].bit_count(),'technology')
    require(start['traits']==case['traits']==req['traits']==s['traits'] and not s['rookie']and not out['practice'] and not req['skipStory'],'initial conditions')
    require(all(out['safety'][k]for k in ('removed','game_exited','save_unchanged')) and out['isolated'],'save protection')
    t=calls(s,arm)
    status=out['status'];cleared=audit['valid']and audit['cleared']and status=='victory'
    sig=hashlib.sha256(json.dumps(dict(request=req,wallet=case['wallet'],style=out['style'],ending=out['ending'],unlocks=out['unlocks'],budget=out['budget']),sort_keys=True).encode()).hexdigest()
    return dict(case=case['case'],name=out['name'],arm=arm,seed=case['seed'],difficulty=case['difficulty'],trait_group=case['trait_group'],
        traits=case['traits'],tech=case['tech'],wallet=case['wallet_label'],policy=out['policy'],scenario=sig,verified=audit['valid'],
        issues=audit['violations'],warnings=audit['warnings'],win=bool(cleared),status=status,rooms=s['room'],chapter=max(audit.get('chapters') or [0]),
        bosses=len(audit.get('principal_bosses')or[]),kills=s['kills'],revives=s['revives'],taken=s['taken'],healed=s['healing'],
        damage=s['damage'],play_seconds=s['playSeconds'],nominal_seconds=s['frame']/60,wall_seconds=out['seconds'],final_hp=s['hp'],
        gold=s['gold'],bones=s['bones'],loadout=[s['skull'],s['nextSkull']],equipment=s['items'],builds=audit.get('skulls',[]),
        travel_x=s['traveledX'],travel_y=s['traveledY'],deferred=s['delayAdjustments'],reacted=s['rescheduledBursts'],
        openings=s['optionalEngagements'],field_uses=s['fieldUses'],late_loot=s['rewardWaits'],trace=out['trace'],tape=out['actions'],
        matched=audit['readback'],probes=audit['held_samples'],**t)
def execute(case,arm,name,*,limit=1150000,kind='evaluation',style='auto'):
    import run
    require(re.fullmatch('[a-zA-Z0-9_-]{1,48}',name) and arm in ARMS and legal(case['traits']),'case request')
    require(choose_tech(case['tech'],case['difficulty'],style)==case['tech'],'illegal technology')
    folder=sandbox.WORK/'runs'/name;profile='controlled-'+name;wallet=sandbox.WORK/'profiles'/(profile+'.json')
    require(not wallet.exists()and not folder.exists(),'refusing to replace a previous observation')
    wallet.parent.mkdir(exist_ok=True,parents=True)
    with wallet.open('x',encoding='utf8')as f:json.dump(case['wallet'],f)
    require(read_wallet(profile)==case['wallet'],'profile read back')
    os.environ['PILOT_MOTIONLOG']='no'
    old=sys.argv
    sys.argv=[str(sandbox.ROOT/'run.py'),'--name',name,'--profile',profile,'--kind',kind,
              '--mode','normal' if case['difficulty']==-1 else 'dm'+str(case['difficulty']),
              '--ablation',arm,'--style',style,'--traits',json.dumps(case['traits']),'--start','castle','--tech',str(case['tech']),
              '--trace-detail','receipts','--motion','search','--avoid','forecast','--risk','on','--unlocks','curated',
              '--sample','960','--limit',str(limit)]
    try:args=run.parse_args()
    finally:sys.argv=old
    run.run(args,name,case['seed'])
    return receipt(folder,case,arm)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('registration',type=Path);ap.add_argument('case');ap.add_argument('arm',choices=ARMS);ap.add_argument('name')
    a=ap.parse_args();reg=load(a.registration)
    c=next(x for x in reg['cases']if x['case']==a.case)
    import run
    require(reg['policy']==run.src_hash()['policy'],'controller differs from frozen version')
    print(json.dumps(execute(c,a.arm,a.name,limit=reg['limit']),ensure_ascii=False))
if __name__=='__main__':main()
