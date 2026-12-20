"""Reconstruct the exact advertised step table and observed paid slots for offline shelf permutations."""
from collections import Counter
def restore(blank,slots,held):
    # Do not propagate the previous shelf's cached counters, or use the
    # final state of this room to score an earlier purchase.
    bonus=Counter(k for k in held if k)
    seeds=Counter()
    for item in slots or []:
        if not item:continue
        row=item.split('|')
        if len(row)!=4:continue
        for key in row[1:3]:
            if key!='None':seeds[key]+=1
    rows=[]
    for line in blank:
        key,_,_,_,table=line.split('|')
        levels=list(map(int,table.split(',')))
        amount=bonus[key]+seeds[key]
        tier=sum(amount>=x for x in levels[1:])
        rows.append(f'{key}|{amount}|{bonus[key]}|{tier}|{table}')
    if not rows or set(bonus)-{r.split('|')[0] for r in rows}:raise ValueError('Incomplete starting inscription table')
    return rows

