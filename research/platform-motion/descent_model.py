"""Compare a velocity impulse to a one-step offset with and without prior vertical speed."""
from collections import Counter
from flight_projection import measured,distribution,score,VARIANTS
from jump_witness import require

EXTENDED=VARIANTS+("rest","carry","turn_rest","turn_carry")


def inspect(episode,frames,plans,events):
    movement=measured(plans,frames,events)
    data=[];other=Counter();non_drop=[]
    for i,models in plans.items():
        starts=models["feedback"][0]["drop"]
        if not starts:
            for test in ("rest","carry"):
                require(models[test]==models["feedback"],"changed unsteered non-descent")
                for a,b in zip(models["later_controls"],models["turn_"+test],strict=True):
                    if a["drop"]:break
                    require(a==b,"changed conditional non-descent")
            other["unchanged_other_requests"]+=1
    by_tick={s["t"]:s for s in events}
    for sample in movement:
        t=sample["t"]
        entry=by_tick[t]
        if sample["kind"]!="drop":
            other["non_drop_events"]+=1
            if t in plans:
                other["non_drop_events_with_predictions"]+=1
                if plans[t]["feedback"]!=plans[t]["carry"]:non_drop.append(t)
            continue
        a=frames[t];b=frames[t+1]
        start=a["y"];change=b["y"]-start;v0=a["vy"]/60;v1=b["vy"]/60
        first={}
        if t in plans:
            for key in ("unfitted","feedback","rest","carry"):
                pred=plans[t][key][0]
                first[key]=dict(error_y=abs(pred["y"]-b["y"]),error_v=abs(pred["vy"]-v1),
                    action=pred["drop"],displacement=pred["y"]-start,vy=pred["vy"])
        clean=(sample["instant"] and sample["same_body"]and sample["same_scene"] and sample["correct_event"]
                and sample["no_extra"]and sample["observed"]is not None)
        same_x=(all((q["key"]&3)==(a["key"]&3)for q in frames[t:t+entry["followup"]["duration"]]))
        data.append(dict(sample,tag=episode,uniform=bool(clean and same_x),steering=bool(clean),same_direction=same_x,
              source_speed=v0,after_speed=v1,delta=change,offset=change-v1,
              delta_speed=v1-v0,first_pose=first,launch_known=a["floor"]>=0,thin=bool(a["deck"]&1),
              boundary_control=entry["mask"],actor_clock=a["clock"],form_code=a["form"]))
    return dict(rows=data,comparison=dict(other),non_drop_changes=non_drop)


def summary(rows):
    out={}
    for name,subset in (("all",rows),("uniform",[v for v in rows if v["uniform"]]),
                        ("steering",[v for v in rows if v["steering"]])):
        first={}
        for k in ("unfitted","feedback","rest","carry"):
            u=[r["first_pose"][k]for r in subset if k in r["first_pose"]]
            first[k]=dict(y=distribution([v["error_y"]for v in u]),vy=distribution([v["error_v"]for v in u]),
                    valid=sum(v["action"]for v in u))
        analyses={}
        for mode in EXTENDED:
            analyses[mode]=score([r["models"][mode]for r in subset if mode in r["models"]])
        out[name]=dict(n=len(subset),targets=sum(x["measurable"]for x in subset),
            measured=sum(x["proposed"]for x in subset),initial=first,scored=analyses,
            constant=distribution([x["offset"]for x in subset if x["instant"]]),
            offset_error=distribution([abs(v["offset"]+.1)for v in subset if v["instant"]]),
            before=distribution([abs(u["source_speed"])for u in subset if u["instant"]]),
            gravity_error=distribution([abs(x["delta_speed"]+40/3600)for x in subset if x["instant"]]))
    return out
