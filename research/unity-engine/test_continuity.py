from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
from epoch_review import entry_log
from impact_review import fact,rollup
from use_review import ledger
import gzip,json,numpy as np

class InterEpisodeBoundaries(TestCase):
    def emit(self,p,mode='both',agent=90.,game=90.,**altered):
        values=dict(mode=mode,previous=1,frames=60,wallStart=13.,wallEnd=14.,
                    managedStart=13.+game,managedEnd=14.+game,policyStart=13.+agent,policyEnd=14.+agent,
                    unscaledStart=102.,unscaledEnd=103.,managedGap=game-87.,policyGap=agent-87.,
                    unscaledGap=2.,managedOffset=game,policyOffset=agent)
        values.update(altered)
        p.write_text('\t'.join(values)+'\n'+'\t'.join(map(str,values.values()))+'\n',encoding='utf8')
    def test_independent_domains(self):
        previous=dict(wallEnd=10.,managedEnd=100.,policyEnd=100.,unscaledEnd=100.)
        with TemporaryDirectory()as root:
            p=Path(root)/'epoch.tsv'
            for mode,ag,g in [('none',0.,0.),('managed',0.,90.),('policy',90.,0.),('both',90.,90.)]:
                self.emit(p,mode,ag,g)
                data=entry_log(p,mode,60,previous)
                self.assertEqual(data['policyGap']>=0,ag!=0.)
                self.assertEqual(data['managedGap']>=0,g!=0.)
    def test_tampering(self):
        previous=dict(wallEnd=10.,managedEnd=100.,policyEnd=100.,unscaledEnd=100.)
        with TemporaryDirectory()as root:
            p=Path(root)/'epoch.tsv'
            for case in [{'policyGap':2},{'frames':61},{'managedEnd':109},{'managedOffset':0.},
                         {'managedStart':99.,'managedEnd':100.,'managedGap':-1.},{'unscaledEnd':'nan'}]:
                self.emit(p,**case)
                with self.assertRaises(RuntimeError):entry_log(p,'both',60,previous)
    def test_actual_control_required(self):
        with TemporaryDirectory()as root:
            p=Path(root)
            tokens=['t'+str(i)for i in range(106)]
            tokens[102]='useGate';tokens[22]='sent'
            (p/'planmeta.json').write_text(json.dumps(dict(columns=' '.join(tokens),width=106)))
            a=np.zeros((3,106),dtype='<f4');a[:,0]=np.arange(3)
            a[2,22]=2048;a[:,102]=[0,2,3]
            def write():(p/'ledger.bin.gz').write_bytes(gzip.compress(a.tobytes()))
            class Wrapper:
                recording=p;num=3
                def __call__(self,k):
                    assert k=='held'
                    return np.array([0,0,2048])
            write()
            self.assertEqual(ledger(Wrapper())[0].tolist(),[0,2,3])
            a[2,22]=0;write()
            with self.assertRaises(RuntimeError):ledger(Wrapper())
            a[2,22]=2048;a[0,102]=4;write()
            with self.assertRaises(RuntimeError):ledger(Wrapper())

class Ownership(TestCase):
    def case(self,kind=None,key='1',credit=0.,over=0.,before_kind=None):
        a=dict(physicalDealt=0.,magicDealt=0.,otherDealt=0.)
        b=dict(a,physicalDealt=credit)
        v=dict(tick=0,targets=1,receiver=[7.],change=over,deaths=0)
        record=dict(key='target',value='7')
        if kind is not None:record.update(actorClass=kind,actorKey='a',actorId=key,receiverClass='Normal')
        pre=dict(record,phase='contact')
        if before_kind is not None:pre['actorClass']=before_kind
        return fact(v,a,b,[pre,dict(record,phase='after')])
    def test_nonplayer_and_unknown(self):
        self.assertEqual(self.case()['source'],'legacy')
        self.assertEqual(self.case('Normal')['source'],'other')
        self.assertEqual(self.case('Player','0')['source'],'unknown')
        self.assertEqual(self.case('PlayerMinion')['source'],'minion_or_mixed')
        self.assertEqual(self.case('Player',before_kind='Boss')['source'],'changed')
    def test_counter_is_not_credit(self):
        a=self.case('Player',credit=7.,over=11.)
        b=self.case('Boss')
        self.assertEqual((a['source'],a['code'],a['relation']),('direct','recorded','high'))
        self.assertEqual((b['code'],b['relation']),('uncredited','low'))
        self.assertEqual(rollup([a,b])['all'],dict(n=2,hp=14.,gross=11.,credited=7.))
