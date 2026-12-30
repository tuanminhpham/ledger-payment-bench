"""Fail closed on corrupted numeric records, using an unmodified source on disk."""
import json
from pathlib import Path
from unittest import TestCase, skipUnless
from records import replay
from service import METHODS
from analyze import run

ROOT = Path(__file__).resolve().parent / 'tables' / '9300'


@skipUnless((ROOT/'measurements.json').exists(),'requires published data')
class Integrity(TestCase):
    def setUp(self):
        self.r = json.loads((ROOT/'measurements.json').read_text())[0]
        self.v = next(r for r in map(json.loads,(ROOT/'verified.jsonl').read_text().splitlines())
                      if r['run']=='trials/9300_spike_A')
        self.assertEqual(self.r['mode'],'spike')

    def test_all_policies(self):
        for i,m in enumerate(METHODS):
            with self.subTest(policy=m):
                self.setUp()
                self.r['slots'][1][8+i]=-2
                with self.assertRaises(AssertionError):
                    replay(self.r)

    def test_scheduling(self):
        self.r['slots'][2][1]=self.r['slots'][1][3]+.195
        with self.assertRaises(AssertionError):
            replay(self.r)

    def test_prefix(self):
        self.r['slots'][1][2]=len(self.r['pairs'])-1
        with self.assertRaises(AssertionError):
            replay(self.r)

    def test_bad_counts(self):
        self.r['frames'][0][-1]+=1
        with self.assertRaises(AssertionError):
            replay(self.r)

    def test_queue(self):
        self.r['slots'][0][6]=-1
        with self.assertRaises(AssertionError):
            replay(self.r)

    def test_xdr_totals(self):
        self.v['successful']-=1
        with self.assertRaises(AssertionError):
            run(self.r,self.v)

    def test_wrong_guest(self):
        self.r['accel']='tcg'
        with self.assertRaises(AssertionError):
            run(self.r,self.v)
