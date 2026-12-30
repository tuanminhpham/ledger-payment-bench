"""Offline checks for timing priorities and conflict resolution, without Core."""
from itertools import product
from random import Random
from unittest import TestCase

from selector import Picker, METHODS, assignment, staged, clock


class TestSelector(TestCase):
    def setUp(self):
        self.model = dict(offset=0., trees=[[1,1.5,1.,-1.]], variant='full',
                          clock={"900":[.8,0.],"1000":[1.1,.5]},
                          residuals={"900":[0.]*200,"1000":[0.]*200})

    def test_conflict(self):
        # The best pair survives. The runner-up can only be served now.
        ranking=[(.9,1,.3,1.5),(.8,2,.95,1.5)]
        self.assertEqual(staged(ranking,5,[0.]*200),2)
        # A next-slot projection after both receipts leaves only the current slot.
        ranking=[(.9,1,.3,.45),(.8,2,.95,1.0)]
        self.assertEqual(staged(ranking,5,[0.]*200),1)

    def test_clock_age_adjustment(self):
        x=(1,.7,1,1.2,.5,100)
        self.assertAlmostEqual(clock(x,[1.1,.5]),1.)
        self.assertLess(clock(x,[1.1,0.]),1.)
        self.assertAlmostEqual(clock((1,.7,2,1.2,.5,100),[1.1,.5]),.01)

    def test_exhaustive_crosscheck(self):
        # Compare all assignments, including empty future slots, without pruning.
        rng=Random(222)
        for _ in range(200):
            cols=[[(rng.randrange(11)/8,i) for i in range(8) if rng.random()<.68] for j in range(3)]
            options=[cols[0],cols[1]+[(0.,-2)],cols[2]+[(0.,-3)]]
            brute=max(((x+y+z,x,i) for (x,i),(y,j),(z,k) in product(*options)
                       if len({i,j,k})==3),default=(0,0,-1))
            self.assertEqual(assignment(cols),brute[2])

    def test_denominator_and_ties(self):
        for m in METHODS:
            w=Picker(m,900,self.model)
            self.assertEqual(w.pick([],5),-1)
            self.assertEqual(w.pick([(14,.2,1,.5,.3,50),(15,.1,1,.5,.3,50)],5),14)
            self.assertEqual(w.pick([(7,.22,2,2.,.1,120),(8,.1,1,1.,.3,50)],2),7)
        pool=[(9,.6,2,.8,.2,190),(10,.3,1,.6,.3,170)]
        for m in ('greedy','fixed','pending'):
            self.assertEqual(Picker(m,900,self.model).pick(pool,5),10)

    def test_no_clock_assumptions_outside_design(self):
        with self.assertRaises(ValueError):
            Picker('future',900,self.model)
        with self.assertRaises(ValueError):
            Picker('fixed',800,self.model)
