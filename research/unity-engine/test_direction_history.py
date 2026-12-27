import unittest
import numpy as np
from direction_history import treatments,predictions,input_sample
from turn_input import masks

class Inputs(unittest.TestCase):
    def test_masks(self):
        k=np.zeros(29,dtype='i4');k[1]=16
        a=treatments();self.assertEqual(len(a),13)
        self.assertEqual(len(set(input_sample(k,7,z).tobytes()for z in a)),13)
        for d in (-1,1):
            for lead in (0,1):
                seq=[0,d if lead else 0,d]
                self.assertTrue(np.array_equal(input_sample(k,7,seq),masks(k,7,d,lead,True)))
        self.assertEqual(input_sample(k,7,[-1,1,0])[5:9].tolist(),[1,2,32,0])
    def test_prediction(self):
        self.assertEqual(predictions([-1,0,0],1),dict(facing=1,current=1,last=1,recent=-1))
        self.assertEqual(predictions([0,-1,1],1),dict(facing=1,current=1,last=-1,recent=-1))
