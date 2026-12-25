"""Boundary checks for the finite client and the clock audit. No game is launched."""
from unittest import TestCase
from sample_lab import configure,settings
from unscaled_review import clocks,check_key
from cadence_panel import options
from epoch_digest import measure
from pathlib import Path
import json,numpy as np

class SampleBoundaries(TestCase):
    def test_same_continuous_profile_as_replay(self):
        for gate in ('load','map'):
            opt=configure('candidate','build01','castle',24000,3,gate)
            self.assertEqual(opt.extra,options(gate))
            self.assertEqual((opt.threads,opt.slots,opt.repeats,opt.mode),(1,1,3,'auto'))
            self.assertIsNone(opt.panel)
            self.assertIsNone(opt.tape)
            self.assertIsNone(opt.envelope)
            self.assertNotIn('LAB_RENDER',opt.extra)
        with self.assertRaises(RuntimeError):settings('off')
        for frames,r in ((0,1),(120001,1),(240,41),(240,0)):
            with self.assertRaises(RuntimeError):configure('candidate','build01','castle',frames,r,'load')
    def test_request_pacing_is_explicit(self):
        opt=configure('recording','checked','mirror',24000,2,'required')
        self.assertEqual(opt.extra['LAB_WAIT_FOR'],'map')
        self.assertEqual(opt.extra['LAB_REQUEST_PACE'],'pace')
        self.assertEqual(opt.extra['LAB_UNSCALED_CARRY'],'1')
        self.assertNotIn('LAB_REQUEST_PACE',settings('load'))
        self.assertNotIn('LAB_REQUEST_PACE',settings('map'))
    def test_policy_time_bypass_disallowed(self):
        q=options('pace')
        self.assertEqual(q['LAB_CLOCK'],'wall')
        self.assertEqual(q['LAB_PACE'],'60')
        self.assertEqual(q['LAB_WAIT_FOR'],'observe')
        self.assertEqual(q['LAB_CONTINUITY'],'none')
    def test_negative_interaction_interval(self):
        t=clocks(3.,62)[[0,24,54,61]]
        raw=check_key(t,np.array([True,True,False,True]),np.float32(660.))
        self.assertLess(raw['cross'],0)
        self.assertFalse(raw['cross_error'])
        self.assertEqual(raw['within_errors'],0)
        shifted=check_key(t+700,np.array([False,True,False,True]),np.float32(660.))
        self.assertGreater(shifted['cross'],.5)
        self.assertFalse(shifted['cross_error'])
        self.assertEqual(shifted['within_errors'],0)
    def test_no_deleted_arms(self):
        sessions=json.loads((Path(__file__).parent/'data/reset-intervals.json').read_bytes())['sessions']
        self.assertEqual(len(measure(sessions)),8)
        with self.assertRaises(ValueError):measure(sessions[:-1])
        sessions[0]['observations'][0]['flags']['0']+=1
        with self.assertRaises(ValueError):measure(sessions)
