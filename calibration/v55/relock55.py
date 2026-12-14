"""Retain K and both unused assignments. Repeat complete K with a stricter item origin check."""
from register55 import *
def replacement():
    plan=sets('student')
    reason='Same measurements, same arms, same budgets and original allocation. K had five unintended head pickups. Only item chests authorize picking gear. K1 retests all assignments; S1/T1 are the first real attempts of S/T. Exclude non-Skul or second skull from successful exits. A Grave is ineligible for item acquisition. Keep all attempts in denominator.'
    return [(n+'1',rows,protocol('student')|dict(panel=n+'1',amendment=reason,predecessor=sha(OUT/(n+'-lock.json'))))for n,rows in plan.items()]
def register():
    assert not (OUT/'S/session.json').exists() and not (OUT/'T/session.json').exists()
    assert len(trials('K'))==33
    for name,rows,note in replacement():
        assert rows==read(OUT/(name[0]+'-order.json'))
        freeze(name,rows,note,[*assets(),CFG/'exam.json',*(OUT/q/'session.json'for q in SURVEYS)])
if __name__=='__main__':register()
