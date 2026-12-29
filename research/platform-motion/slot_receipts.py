"""Normalize annotated item slots before comparing them to an inventory of plain item IDs."""
from collections import Counter
from retail_observation import must,snapshots
from shelf_results import consider_gear


def split_slots(observation):
    result=[]
    for text in observation["slots"]or[]:
        if not text:
            result.append("")
            continue
        fields=text.split("|")
        must(len(fields)==4 and all(fields),"annotated item")
        result.append(fields[0])
    must(Counter(v for v in result if v)==Counter(observation["items"]or[]),"different representations")
    return dict(observation,slots=result)


def link(row,selection,states):
    original=states[row["t"]];actual=states[row["t"]+selection["wait"]]
    require_slot=tuple(row["slots"])==tuple(original["slots"]or[])
    must(selection["t"]==row["t"] and selection["id"]==row["id"] and
        original["room"]==actual["room"]==row["room"],"identity")
    must(consider_gear(row,original,actual)==selection["slot_check"],"first representation")
    must(original["gold"]-actual["gold"]==row["price"],"net payment")
    before=split_slots(original);next0=split_slots(actual)
    corrected=consider_gear(row,before,next0)
    return dict(t=row["t"],order=row["replacing"],name=selection["article"],pre_readback=require_slot,
            legal=corrected["slot_valid"],fields=corrected,checked=bool(corrected.get("exact") and require_slot))


def audit(folder,quotes,history):
    states={row["frame"]:row for row in snapshots(folder)[0]}
    bid={(r["t"],r["id"]):r for r in quotes if r["committed"]and r["group"]=="equipment"}
    checks=[link(bid[k["t"],k["id"]],k,states)for k in history["attempts"]if k["group"]=="equipment"and k["paired"]]
    return checks


def summarize(rows):
    candidates=[q for q in rows if q["order"]>=0]
    return dict(total=len(rows),with_slot=len(candidates),updated=sum(v["fields"].get("item_added",False) for v in candidates),
        entered=sum(v["fields"].get("position",False) for v in candidates),removed=sum(v["fields"].get("old_removed",False)for v in candidates),
        exact=sum(v["checked"] for v in candidates),
        viable=sum(v["legal"] and v["pre_readback"]for v in candidates),
        incomplete=[v for v in candidates if not v["checked"]])
