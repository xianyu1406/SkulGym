"""Drive the full decision path on previously sealed external observations.
Also request the next choice at the end of an interrupted trial. Never a score.
"""
from basech import *
from chapter import Director

def replay(n,vid,limit=480):
    row=runs(n)[vid]
    f=batch(n)/row["file"]
    assert sha(f)==row["sha256"]
    t=0
    for unit in stream(f):
        if unit["kind"]=="spawn":
            c=Director(unit["state"],row)
        if unit["kind"]=="frame":
            dec,key=c.select()
            if key!=unit["key"]:
                return dict(t=t,original=unit["key"],choice=key,nav=c.dec["nav"])
            e,stop=c.tick(key,unit["state"]);t+=1
            if stop or t>=limit:break
    d,key=c.select()
    return dict(matched=t,next=key,nav=c.dec["nav"])

if __name__=="__main__":
    for row in runs("n03"):
        z=replay("n03",row["id"])
        print(row["id"],z)
        assert z["matched"]==row["frames"]
