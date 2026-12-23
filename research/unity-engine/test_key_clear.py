from unittest import TestCase
import numpy as np
from key_review import compare

def compare_stream(masks,d,u,clears,prev,last):
    cast=lambda a:np.array(a,dtype='i8')
    return compare(cast(masks),cast(d),cast(u),0,cast(clears),cast(prev),cast(last))

class NativeKeyHistory(TestCase):
    def test_no_history_reset(self):
        proof=compare_stream([2,2,0],[2,0,0],[0,0,2],[0]*3,[0,2,2],[0,2,2])
        self.assertFalse(any(mask.any()for mask in proof.values()))
    def test_clear_still_reported_in_strict_metric(self):
        proof=compare_stream([6144,2],[6144,0],[0,0],[0,262143],[0,0],[0,2])
        self.assertTrue(proof['raw_pressed'][1])
        self.assertTrue(proof['raw_released'][1])
        self.assertFalse(any(mask.any()for key,mask in proof.items()if not key.startswith('raw_')))
    def test_no_clear_cannot_excuse_a_gap(self):
        proof=compare_stream([6144,2],[6144,0],[0,0],[0,0],[0,0],[0,2])
        for key in ['pressed','released','prior_before_clear','native_last']:
            self.assertTrue(proof[key][1])
    def test_single_key_clear_does_not_mask_another(self):
        proof=compare_stream([2048,1],[2048,0],[0,0],[0,2048],[0,0],[0,0])
        self.assertTrue(proof['pressed'][1])
        self.assertFalse(proof['released'][1])
        self.assertTrue(proof['interpreted_pressed'][1])
    def test_bad_last_bit_is_independently_detected(self):
        proof=compare_stream([2048,0],[2048,0],[0,0],[0,2048],[0,0],[0,2048])
        self.assertTrue(proof['native_last'][1])
        self.assertTrue(proof['interpreted_released'][1])
