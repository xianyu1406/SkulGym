"""A partial-identification bound for the existing stock estimator.
Keep inventory, cash, probabilities and all alternatives fixed at each observed decision.
"""
from __future__ import annotations
from collections import Counter
import math,json,sys
from pathlib import Path

def require(x,why):
    if not x:raise ValueError(why)
def range_at_bid(v):
    """Only the estimated cost of replacing an item when there is a vacancy changes."""
    n=v['occupied'];score=v['priority'];margin=v['margin']
    require(type(n)is int and 0<=n<=9 and all(math.isfinite(t)for t in (score,margin)),'inputs')
    if not v['evaluated']:return 'unpriced'
    if n==9:return 'full'
    # The upper bound on the change in any best-of-k payoff is at most 4.
    # Leave a gap at the decision boundary for arithmetic rounding.
    if score==75.:return 'already_capped'
    if score==-100. and margin+4.<-1e-4:return 'still_negative'
    return 'undetermined'

def bound(bids):
    counts=Counter();rooms={};price_check=0;paid=0
    for x in bids:
        case=range_at_bid(x);counts[case]+=1
        g=rooms.setdefault(x['room'],dict(records=0,priced=0,vacant=0,possible=0,refreshes=0,cash=0))
        g['records']+=1;g['priced']+=int(x['evaluated']);g['vacant']+=int(x['occupied']<9 and x['evaluated'])
        g['possible']+=int(case=='undetermined')
        if x['issued']:
            require(x['mask']&2048 and x['elapsed']==1 and x['price']>0 and x['gold']-x['after']==x['price'],'interaction and payment')
            g['refreshes']+=1;g['cash']+=x['price'];price_check+=1;paid+=x['price']
    return dict(records=len(bids),rooms={str(k):v for k,v in rooms.items()},classified=dict(counts),
        consumed=price_check,paid=paid,opportunity_unknown=counts['undetermined'])
if __name__=='__main__':
    x=json.loads(Path(sys.argv[1]).read_bytes())
    require(x['schema']=='visible-stock/v1'and all(bound(row['observations'])==row['summary']for row in x['episodes']),'result')
    for row in x['episodes']:
        r=row['summary'];print(r['classified'],'paid refreshes',r['consumed'],'visible gold',r['paid'])
