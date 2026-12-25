"""Finite idle-machine measurement. Does not launch clients, change a setting or retry work."""
from engine_run import *
from resources import Guard,ResourceMeter
from capacity import ceiling
def watch(tag,seconds):
    must(5<=seconds<=1800,'bounded observation')
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    path=e/'核验'/(slug(tag)+'.json')
    must(not path.exists(),'do not overwrite')
    guard=Guard()
    samples=[];begin=time.monotonic();meter=ResourceMeter([d,e])
    try:
        while time.monotonic()-begin<seconds:
            if (d/'STOP').exists()or(e/'STOP').exists():break
            if any((p.info['name']or'').lower()=='skul.exe'for p in psutil.process_iter(['name'])):break
            time.sleep(.5)
            x=meter.sample(True)
            samples.append(dict(age=round(time.monotonic()-begin,2),facts=x,eligible=ceiling(guard,x)['max_safe']))
    finally:meter.close()
    must(bool(samples),'no idle measurements')
    result={k:dict(min=min(r['facts'][k]for r in samples),max=max(r['facts'][k]for r in samples))for k in ['available','free','page_total','page_used','system_disk','gpu_free','cpu']}
    candidates=[r['eligible']for r in samples]
    save(path,dict(finished=stamp(),readings=samples,range=result,minimum=min(candidates),
       eligible_observations=sum(n>0 for n in candidates),source=sha(Path(__file__)),guard=sha(here/'resources.py')))
    print('DONE',tag,len(samples),'eligible',sum(n>0 for n in candidates),'floor',min(candidates),result)
if __name__=='__main__':watch(sys.argv[1],float(sys.argv[2]))
