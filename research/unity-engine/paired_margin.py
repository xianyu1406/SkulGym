"""Audit two sequential observations per admission without assuming either clock is exact."""
from engine_run import *
from rolling_lab import LANES,WAVES,active_limits,versions
from intake_alignment import verify
from capacity import needed_disk

def observations(e,s):
    must(s['methods']==versions()and s['qualified'],'registered and complete')
    rows=[];phase=s['phase'];extra=512 if phase=='fixed'else 1408
    for measurement in s['records']:
        h=e/'实验'/slug(measurement['tag'])
        limits=read(h/'preflight.json');cfg=Guard(**limits['guard']);page=limits['facts']['page_total']
        must(cfg==Guard() and limits['slots_requested']==LANES,'guard revision')
        opt=read(h/'manifest.json')['options'];cost=needed_disk(opt['frames'],960,1,1)*WAVES
        def eligible(v,private):return active_limits(v,private,cfg,page,extra,e.drive[0],cost)
        for client in measurement['parts']:
            ticket=client['ticket'];path=h/('slot%02d'%ticket)/'admission.json'
            must(sha(path)==client['receipt'],'receipt source')
            a=read(path);p=a['paired'];points=p['attempts']
            must(eligible(a['sample'],a['peers'])==p['legacy']and a['full_reserve']==points[-1]['bounds'] and
                verify(p,cfg,eligible),'same guard')
            initial=p['legacy']['commit']-extra
            values=[z['bounds']['commit']-extra for z in points]
            aligned=points[-2:]
            must(all(z['seconds']<=.025 and min(z['bounds']['commit'],z['bounds']['physical'])>=extra for z in aligned),'extra headroom')
            rows.append(dict(name=h.name,slot=ticket,physical=a['physical_lane'],measurement=sha(path),mode=measurement['variant'],
               peers=len(a['peers']),earlier=initial,minimum=min(values[-2:]),times_us=[z['seconds']*1e6 for z in points],
               readings=len(points),minimum_cpu_seconds=min(v['cpu_minimum_seconds']for v in points),lag_s=points[-1]['sample']['at']-a['sample']['at'],ever_held=any(z['bounds']['reasons']for z in points),
               earlier_held=bool(p['legacy']['reasons']),first_held=bool(points[0]['bounds']['reasons']),
               peer_change=len(a['peers'])!=aligned[-1]['bounds']['held'],diff=values[0]-initial,
               gaps=[z['issue']for z in points if z['issue']]))
    return rows
def distribution(rows):
    totals=Counter()
    for r in rows:
        totals.update(clients=1,with_peer=bool(r['peers']),original_deferred=r['earlier_held'],
            first_fresh_held=r['first_held'],ever_held=r['ever_held'],extra_samples=r['readings']-2,
            windows=r['readings'],extra_client=int(r['readings']>2),unstable=len(r['gaps']),
            sign_change=int(r['first_held']!=r['earlier_held']),peer_change=r['peer_change'])
    spans=[x for r in rows for x in r['times_us']]
    gaps=[r['diff']for r in rows if r['peers']and not r['peer_change']]
    return dict(totals=totals,minimum_cpu_seconds=min(r['minimum_cpu_seconds']for r in rows),bracket_us=summary(spans),first_difference_mib=summary(gaps),
           lowest_consecutive_commit_margin=min(r['minimum']for r in rows),
           decision_s=summary([r['lag_s']for r in rows]))
def report(source,out):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(source)+'.json');s=read(p)
    records=observations(e,s);all0=distribution(records)
    counts={k:distribution([q for q in records if q['mode']==k])for k in sorted({x['mode']for x in records})}
    save(e/'核验'/(slug(out)+'.json'),dict(origin=sha(p),operator=sha(Path(__file__)),phase=s['phase'],
       metrics=all0,cohorts=counts,clients=records,
       scope='Acceptance measured after fresh checks, not a proof of historical counterfactual eligibility. Signed adjustments can move in both directions. Supervisor time is inside end-to-end queue time.'))
    print('MARGINS',all0)
if __name__=='__main__':report(*sys.argv[1:3])
