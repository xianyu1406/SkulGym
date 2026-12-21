"""No private data needed. Checks sample construction, a gradient, data isolation, and sorting."""
from learning import (extract,weights,unpack,export,digest,forward,step,init,np,fit_schedule)
from training_order import schedule
from pathlib import Path
import tempfile,unittest
def demo(n=60):
    rng=np.random.default_rng(7319)
    a=np.zeros((n,56),'<f4')
    a[:,:40]=rng.uniform(0,1,(n,40));a[:,36]=rng.integers(0,2,n)
    a[:,42]=100;a[:,43]=120;a[:,47]=np.arange(n)*3;a[:,48]=1
    a[:,50]=.05;a[:,52]=6
    return a
class NumericalTests(unittest.TestCase):
    def test_isolation(self):
        a=demo();x,y,v,m=extract(a)
        a[1:,:40]=0;a[1:,45]=1;a[1:,46]=50;a[:,49]=32
        X,Y,V,M=extract(a)
        np.testing.assert_array_equal(x[0],X[0])
        self.assertEqual(Y[0,1],1);self.assertEqual(y[0,1],0)
        self.assertEqual(V[0,3],0);self.assertEqual(v[0,3],1)
        net=init(2233);u=forward(x,net)[0]
        old=weights(x,m,u);m[:,5:]=np.nan
        np.testing.assert_array_equal(weights(x,m,u),old)
    def test_horizons(self):
        a=demo(8);x,y,v,m=extract(a);self.assertEqual(len(x),1)
        self.assertTrue(np.all(x[0,44:]==0))
        for starting,expected in [(1,[1,1,1,1]),(2,[0,1,1,1]),(3,[0,1,1,1]),(7,[0,0,1,0])]:
            t=a.copy();t[starting:,45]=3
            np.testing.assert_array_equal(extract(t)[1][0],expected)
        self.assertEqual(extract(a[:7])[0].shape,(0,64))
        t=a.copy();t[-1,48]=2;self.assertEqual(len(extract(t)[0]),0)
        t=a.copy();t[1:,47]+=3;self.assertEqual(len(extract(t)[0]),0)
        t=a.copy();t[0,40]=1;self.assertEqual(len(extract(t)[0]),0)
        t=a.copy();t[4,48]=2
        with self.assertRaises(AssertionError):extract(t)
        t=a.copy();t[4,47]-=1
        with self.assertRaises(AssertionError):extract(t)
    def test_round_trip(self):
        a=demo();x,y,v,m=extract(a);net=init(7240)
        with tempfile.TemporaryDirectory()as p:
            path=Path(p)/'model.json'
            export(path,net);net2=unpack(path)
            self.assertTrue(all(np.array_equal(l,r)for l,r in zip(net,net2,strict=True)))
            np.testing.assert_array_equal(forward(x,net)[0],forward(x,net2)[0])
            with self.assertRaises(FileExistsError):export(path,net)
    def test_gradient(self):
        # Small random positive inputs chosen away from ReLU kinks.
        rng=np.random.default_rng(201)
        x=rng.uniform(0,.4,(7,64));m=rng.uniform(0,1,(7,4));m[:4,3]=0
        y=rng.integers(0,2,(7,4));net=[q.astype('f8')for q in init(913)]
        grads=step(x,y,m,net)
        def loss():
            p=forward(x,net)[0]
            return -np.sum(m*(y*np.log(p)+(1-y)*np.log1p(-p)))/len(x)
        for block,g in zip(net,grads,strict=True):
            for idx in (np.argmax(np.abs(g)),len(g.ravel())//2):
                values=block.ravel();hold=values[idx];eps=1e-6
                values[idx]=hold+eps;plus=loss()
                values[idx]=hold-eps;minus=loss()
                values[idx]=hold;self.assertAlmostEqual(g.ravel()[idx],(plus-minus)/(2*eps),places=6)
    def test_placement(self):
        ok=np.ones(200,bool);ok[1::6]=False;plan,note=schedule(ok,130,31)
        self.assertGreater(note['removed'],0)
        self.assertTrue(np.all(ok[plan['C']]))
        self.assertTrue(np.all(plan['A'][ok[plan['A']]]==plan['C'][ok[plan['A']]]))
        a=demo(220);x,y,v,m=extract(a);z=np.column_stack([x,y,v]);cfg=dict(epochs=1,batch=32,lr=.0002)
        a,k=fit_schedule(plan['A'],1,z,cfg);b,l=fit_schedule(plan['A'],1,z,cfg)
        self.assertEqual(k,5);self.assertEqual(k,l)
        self.assertEqual([digest(t)for t in a],[digest(t)for t in b])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('run without -O')
    unittest.main()
