"""Export only lane-relative counts, time offsets, outcome labels and public assertions."""
from engine_run import *
from sampling_contract import verify
def export(key,destination):
    e=envroot('SKUL_EVIDENCE')/'核验'
    observer=read(e/(slug(key)+'_observed.json'));root=e/key
    profiles=read(root/'services.json');epochs=read(root/'episodes.json')
    rows=[]
    for name,service in profiles.items():
        q=observer['groups'][name]
        must(not q['failures']and not q['counts']['pressure_samples'],'example scope')
        lookup={(r['slot'],r['index']):r['exposure']['fighting']['n']for r in q['rows']}
        raw=epochs[name];origin=min(v['start']for v in raw)
        intervals=[dict(lane=t['slot'],index=t['seq'],start=t['start']-origin,end=t['stop']-origin,controls=t['frames'],
             eligible=lookup[t['slot'],t['seq']],steps=t['checks']['fixed_steps'],engine_time=t['logic_s'],outcome=t['terminal'])for t in raw]
        checks=dict(controls=service['controlled_inputs'],steps=service['fixed_steps'],eligible=q['counts']['ready_combat'],
              seconds=service['wall_active'],speed=service['logic_speed'],control_rate=service['effective_active_hz'],
              usable_rate=q['counts']['aggregate_combat_hz'],outer_rate=service['inclusive_hz'],
              outer_usable=q['counts']['aggregate_combat_cold_hz'],overlap=service['overlap_fraction'])
        rows.append(dict(scene=service['case'],lanes=service['slots'],lifecycle=service['wall_inclusive'],intervals=intervals,expected=checks))
    save(destination,dict(total=observer['controls'],cases=rows,
        note='Same wall domain per cohort, offsets normalized to each first active input. Two segments per lane. The active denominator includes gaps between episodes. Exposure counts are task-specific.'))
    verify(destination)
if __name__=='__main__':export(sys.argv[1],Path(sys.argv[2]))
