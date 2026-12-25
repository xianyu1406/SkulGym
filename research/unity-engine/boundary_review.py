"""Check manipulation delivery, clocks and next-segment outcomes for natural UI boundaries."""
from engine_run import *
from session_health import lane
from service_review import service
from poll_service import observation
from collections import Counter,defaultdict
import statistics

def evaluate(key,summary):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');src=e/'work'/(slug(key)+'.json');v=read(src)
    receipts=e/'work'/(key+'-receipts')
    must(read(receipts/'study.json')['source']==sha(src),'frozen design')
    results=[];data={};by=defaultdict(list)
    for item in v['schedule']:
        prior=item['source'];tag=item['name'];kind=item['mode']
        for name in dict.fromkeys([prior,tag]):
            home=e/'实验'/slug(name);slot=home/'slot01'
            cert=read(receipts/(name+'.json'))
            must(all(sha(home/obj)==cert[k]for obj,k in [('manifest.json','config'),('timing.json','timing'),('safety.json','safety')]),'receipt')
            q=read(home/'manifest.json');s,r=service(home)
            must(q['group']==item and q['options']['extra']==v['extra']and s['programs']==[v['version']],'conditions')
            analysis=observation(home,1,len(r),read(d/'builds'/v['program']/'calls.json'),True)
            events=lane(slot,len(r));must(events['attributed'],'log mapping')
            data[name]=dict(work=s,binding=analysis,health=events)
        control=read(e/'实验'/prior/'slot01/boundary.json')
        prefix=data[prior]['health']['episodes'][0];next0=data[tag]['health']['episodes'][-1]
        observed=bool(control['hit']and control['trigger']and control['actual']==prefix['frame'])
        preserved=(not prefix['blocked']and not prefix['dialogue']and control['quiet_replies']>=2)if kind=='settled'else prefix['dialogue']
        measure=data[tag]['binding']['rows'][-1]
        costs=[data[k]['work']['wall_inclusive']for k in dict.fromkeys([prior,tag])]
        pressure=sum(data[k]['work']['resources']['pressure']for k in dict.fromkeys([prior,tag]))
        reported=any(data[k]['binding']['failures']for k in dict.fromkeys([prior,tag]))
        output=dict(name=tag,mode=kind,hit=bool(observed and preserved),pressure=pressure,check_warning=reported,
            trigger=control['trigger'],stop_at=control['actual'],next_frames=next0['frame'],first_exc=prefix['observed_issues'],
            dialogue=prefix['dialogueName'],reset_during_dialogue=prefix['dialogue'],
            typing_fault=next0['typing_fault'],next_room=next0['room'],entry_mismatch=next0['at_start']['blocked'],
            next_terminal=next0['terminal'],next_why=next0['why'],blocked_tail=next0['blocked_no_visible_dialogue']['tail'],
            longest_block=next0['blocked_no_visible_dialogue']['length'],usable=measure['exposure']['fighting']['n'],
            duration=sum(costs),boot_after_cut=data[tag]['work']['boot_s']['mean']if kind=='cold'else 0.,
            reset=next0['reset_s'],end_issues=next0['observed_issues'])
        results.append(output);by[kind].append(output)
        print(tag,kind,output['hit'],output['dialogue'],output['typing_fault'],output['next_terminal'],output['next_room'],output['blocked_tail'])
    summary0={k:dict(total=len(rows),received=sum(r['hit']for r in rows),triggered=sum(r['typing_fault']for r in rows),
       stops=sum(r['next_terminal']=='stop'for r in rows),tail_median=statistics.median(r['blocked_tail']for r in rows),
       next_room_median=statistics.median(r['next_room']for r in rows),active_combat_median=statistics.median(r['usable']for r in rows),
       pressure=sum(bool(r['pressure'])for r in rows),warnings=sum(r['check_warning']for r in rows),
       second_start_median=statistics.median(r['boot_after_cut']+r['reset']for r in rows))for k,rows in by.items()}
    save(e/'核验'/(slug(summary)+'.json'),dict(results=results,summary=summary0,raw=data,source=sha(src),analysis=sha(Path(__file__)),
          limits='Different launches can generate different game states. Exact trigger and exposure retained, no replays selected by outcome.'))
    print('VERIFIED',summary0)
if __name__=='__main__':evaluate(*sys.argv[1:3])
