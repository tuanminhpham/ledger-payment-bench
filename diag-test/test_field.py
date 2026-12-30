"""Deterministic scheduling tests without a running network."""
from unittest import TestCase
from field import DWELL, gateway, waits, wait_until


class Clock:
    def __init__(self):
        self.value=900.

    def time(self):
        return self.value

    def advance(self,duration):
        self.value+=duration


class TestGateway(TestCase):
    def test_timed_holds_do_not_block_the_other_leg(self):
        clock=Clock()
        calls=[]
        def submit(node,tx):
            calls.append(tx)
            clock.advance(.0001)
            return {'status':'PENDING'}
        todo=[(i,dict(node=4+i%2,scheduled=.01*i)) for i in range(6)]
        gateway(todo,900.,[(0,1,1.6),(1,2,.35),(0,0,0.)],submit,clock.time,clock.advance)
        self.assertEqual(calls,[1,2,4,5,3,0])
        nominal=[(1.602,.002),(.002,.002),(.002,.002),
                 (.002,.352),(.002,.002),(.002,.002)]
        for (i,r),(a,b) in zip(todo,nominal,strict=True):
            self.assertAlmostEqual(r['sent'],900.+.01*i)
            self.assertAlmostEqual(r['middle']-r['sent'],a)
            self.assertAlmostEqual(r['http']-r['middle'],b)
            self.assertAlmostEqual(r['ack']-r['http'],.0001)
            self.assertEqual(r['status']['status'],'PENDING')

    def test_sham_and_bad_assignments(self):
        self.assertEqual(waits(0,(0,0,0)),(DWELL,DWELL))
        for assignment in [(2,1,.35),(0,3,.85),(0,1,-.2)]:
            with self.assertRaises(AssertionError):
                waits(0,assignment)

    def test_minimum_service_clock(self):
        clock=Clock()
        for gap in (.200,.125,.500):
            due=clock.time()+gap
            self.assertGreaterEqual(wait_until(due,clock.time,clock.advance),due)
