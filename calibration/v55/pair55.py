"""Small standalone viewer for the complete successful transfer and its initial attempt."""
from replay55 import *

def matched(out,filename):
    successes=[int(r['id'])for r in csvread(out/'chain.csv') if r['phase']=='L'and r['two']=='1']
    assert successes
    selected={(k,i)for k in ('L','T1')for i in successes}
    render(out,['L','T1'],filename,selected)
    return len(selected)
if __name__=='__main__':
    count=matched(OUT/'results','two-room.html')
    from shutil import copyfile
    copyfile(OUT/'results/two-room.html',ROOT.parent/'SkulGym-V5.5-Two-Room.html')
    print('paired recordings',count)
