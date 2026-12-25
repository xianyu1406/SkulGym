from unittest import TestCase
from boundary_probe import Boundary,ObserveReply
from types import SimpleNamespace
from session_health import longest,scan
import numpy as np

class SignalChecks(TestCase):
    def test_tail(self):
        self.assertEqual(longest(np.array([0,1,1,1,0,1],dtype=bool)),dict(start=1,length=3,tail=1))
        self.assertEqual(longest(np.array([1]*10,dtype=bool)),dict(start=0,length=10,tail=10))
        self.assertEqual(longest(np.zeros(3,dtype=bool))['tail'],0)
    def test_episode_attribution(self):
        start,data=scan(['NullReferenceException','  at Foo.Method ()','[Load Stage] Castle, stage 0',
               'IndexOutOfRangeException: invalid','  at (wrapper dynamic-method) UI.NpcConversationBody+<CType>.DMD<X>()',
               '[Load Stage] HardmodeCastle, stage 0','[Warning] unrelated'])
        self.assertEqual(start,[3,6]);self.assertEqual([x['stage']for x in data],[-1,0])
        self.assertIn('NpcConversationBody',data[1]['owner'])
    def test_sampling_boundary(self):
        base=dict(frame=48,chapter='scene',room=3,hp=1,blocked=True,dialogue=True,map='present')
        for x in ['open','cold']:
            probe=Boundary(x,900);self.assertFalse(probe.observe(dict(base,room=2)))
            self.assertTrue(probe.observe(base))
            self.assertEqual(probe.end,48)
        gate=Boundary('settled',900);self.assertFalse(gate.observe(base))
        def clear(t,**kw):return dict({**base,'frame':t,'blocked':False,'dialogue':False},**kw)
        self.assertFalse(gate.observe(clear(96)))
        self.assertFalse(gate.observe(clear(144,map='')))
        self.assertFalse(gate.observe(clear(192)))
        self.assertTrue(gate.observe(clear(240)))
        self.assertEqual(gate.end,240)
    def test_reply_never_edited(self):
        a=SimpleNamespace(frames=20000)
        answer=dict(state=dict(frame=480,chapter='X',hp=5,room=4,dialogue=True,map='entry',blocked=True))
        client=SimpleNamespace(call=lambda *v,**k:answer)
        w=ObserveReply(client,a,Boundary('open',a.frames));before=repr(answer)
        self.assertIs(w.call('auto',frames=48),answer)
        self.assertEqual(before,repr(answer))
        self.assertEqual(a.frames,480)
