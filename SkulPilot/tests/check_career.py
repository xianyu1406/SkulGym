from pathlib import Path
import tempfile,sys,json,copy
if __name__=='__main__'and len(sys.argv)>1:sys.path.insert(0,str(Path(__file__).resolve().parent/sys.argv[1]))
else:sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pilot.career import *
from pilot.wallet import settle
from pilot.config import RunConfig
def raises(a):
    try:a()
    except ValueError:return
    raise AssertionError('unexpected accepted profile')
def checks():
    initial=dict(darkQuartz=0,unlocked=[],previous=None)
    items=roster()
    assert len(items)==47
    assert len(collection_summary(initial)['missing'])==47
    free=requested=CAPS
    test=opening(initial,'preset',CAPS,10,'auto',['Item|CloneStamp','Item|RecoveryRoot'])[0]
    assert set(test['customStart'])==set(test['unlocked'])
    assert collection_summary(test,('CloneStamp',))['complete']
    assert not collection_summary(test)['complete']
    assert collection_summary(dict(unlocked=list(items)))['all_complete']
    assert choices('RecoveryRoot,VoodooDoll',items)==['Item|RecoveryRoot','Item|VoodooDoll']
    raises(lambda:choices('no-existent',items))
    raises(lambda:opening(initial,'earned',CAPS,0,'auto'))
    raises(lambda:opening(test,'earned',CAPS,-1,'auto'))
    raises(lambda:opening(test,'preset',CAPS,-1,'auto',['Item|CloneStamp']))
    raises(lambda:opening(initial,'earned',CAPS,-1,'auto',['Item|CloneStamp']))
    for j,cap in enumerate([CAPS,(0,)*12,(2,1,1,1,4,6,0,0,4,0,0,0)]):
        credits=0
        current=copy.deepcopy(initial)
        for n in range(12):
            mode_id=n-1
            spent=opening(current,'earned',cap,mode_id,'auto')
            start,levels,record=spent
            assert all(i<=v for i,v in zip(levels,cap))and legal(levels)
            assert sum(levels)==0 if n==0 or j==1 else sum(levels)>0
            req=RunConfig(difficulty='normal'if mode_id<0 else 'dm'+str(mode_id),traits=levels,start='castle').payload(2)
            req['techMask']=allowed(mode_id)
            info=dict(before_profile=current,request=req,style='auto',career=record)
            assert review_opening(info,start)
            assert not review_opening(info,dict(start,darkQuartz=start['darkQuartz']+1))
            assert start['darkQuartz']+record['price']==current['darkQuartz']
            assert start['development']['spent']==total(catalogue()['costs'],levels)
            if n>0:assert current['rescued']==15
            end=dict(frame=999,darkQuartz=start['darkQuartz']+5500,unlocked=start['unlocked'],outcome='victory',rescued=15,freedHere=15 if n==0 else 0)
            audit=dict(name='simulated-'+str(n),mode=mode_id,policy='a'*64,frames=999,valid=True,cleared=True,mirror_credit=mode_id>=0,outcome='victory',rescued=15,rescue_valid=True,permanent_quotes=['Item|CloneStamp'],permanent_paid=0)
            if n>0:raises(lambda:settle(start,dict(end,rescued=3),audit))
            current=settle(start,end,audit)
            assert current['development']['offers']['Item|CloneStamp']==n+1
            assert current['development']['episodes']==n+1
            credits+=5500
            assert current['darkQuartz']+current['development']['spent']==credits
        assert tuple(current['development']['levels'])==cap
        assert cleared_prefix(current)==11
    print('paid progression ✓ 3 profiles x 12 simulated settlements / field constraints / carry over / no free levels / 47 unlockables')
if __name__=='__main__':checks()
