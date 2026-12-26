from service_receipts import attribute_upgrade,validate_shelf
import unittest

def state(t, gear, ids=None, stock=None,focus=None):
    ids=ids or [12]
    return dict(frame=t,map='fixture',room=1,objectIds=ids,objectNames=['MagicalSlime/x']+['DroppedGear/x']*(len(ids)-1),
        objects=[0,0,1,1,1,0]*len(ids),interacting=12 if focus is None else focus,prices=[0]*len(ids),
        stock=stock or ['']*len(ids),slots=gear,skull='A',nextSkull='B',bones=20)
class Services(unittest.TestCase):
    def test_one_debit_cannot_become_two_awakens(self):
        a=state(10,[]);b=state(50,[]);c=state(55,[]);d=state(98,[])
        c['bones']=10;d['bones']=10;d['skull']='C'
        self.assertEqual(attribute_upgrade(a,[b,c,d],10,50),(None,None))
        self.assertEqual(attribute_upgrade(b,[c,d],10,101),(55,98))
        self.assertEqual(attribute_upgrade(b,[c,d],20,101),(None,None))
        d['skull'],d['nextSkull']='B','A'
        self.assertEqual(attribute_upgrade(b,[c,d],10,101),(55,None))
    def test_drop_needs_an_acquisition_witness(self):
        a=state(5,['one']);b=state(12,['one'],[12,22],['','Item|one|blue'],22)
        c=state(14,['one','one'])
        target=dict(bids=[dict(kind='MagicalSlime',action='service duplicate',extra='expected one at 0')])
        take=dict(room=1,chosen='act Item one',frame=12,slots=['one'])
        keys=[0]*16;keys[5]=keys[12]=2048
        for after,other,ans in [([b,c],[],True),([b],[],False),([b,c],[dict(room=1,chosen='act Chest',frame=10,slots=['one'])],False)]:
            self.assertEqual(validate_shelf(a,target,after,keys,other+[take])['okay'],ans)
        keys[12]=0
        self.assertFalse(validate_shelf(a,target,[b,c],keys,[take])['okay'])
if __name__=='__main__':unittest.main()
