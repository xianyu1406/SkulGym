import unittest
from route_exposure import summarize

class Contact(unittest.TestCase):
    def test_focus_change(self):
        samples=[]
        for t,g in enumerate(['x','a','x','x']):
            samples.append(dict(room=1 if t<3 else 2,frame=t,objectIds=[101],objectNames=['InteractionInvoker/a'],
                 interacting=101,objects=[1,1,1,1,1,0],footX=2.,footY=3.,why='go',map='m',chapter='A'if t<3 else 'B',
                 essence=g,skull='X'))
        buttons=[0,0,2048,0];logs=[dict(frame=2,room=1,chosen='act story',bids=[])]
        paths=[dict(room='1',requested='1',why='story next',focused='101',movement='3',tick=str(i),ground='1',
                    **{'from':str(v)})for i,v in enumerate((3,3,4,3))]
        r=summarize(samples,buttons,logs,paths)
        self.assertTrue(r['advanced'])
        self.assertEqual(r['transitions'],{'3>4':1,'4>3':1})
        self.assertEqual(r['alternations'],1)
        self.assertEqual(r['interaction'][0]['t'],2)
        self.assertEqual(r['first_next'],3)
    def test_held(self):
        one=dict(room=1,objectIds=[101],objectNames=['BossGate/a'],interacting=101,objects=[0,0,1,1,1,0],footX=1,footY=1,
               why='hold',map='m',chapter='A',essence='',skull='X')
        data=summarize([dict(one,frame=0),dict(one,frame=1)],[2048,2048],[],[])
        self.assertEqual(len(data['interaction']),1)
        self.assertFalse(data['advanced'])
