from unittest import TestCase
from itertools import product
from analyze import diff, evaluate
from math import isclose


class Controls(TestCase):
    def test_deadlines(self):
        self.assertEqual(evaluate({1,2,3,4},[{1,2},{2,3}]),(3,2))
        self.assertEqual(evaluate({1,2,3},[{1,2,3},{1,2},{1}]),(3,3))
        self.assertEqual(evaluate({1,2,3},[set(),set()]),(0,0))

    def test_all_intervals(self):
        intervals=[set()]+[set(range(i,j+1)) for i in range(3) for j in range(i,3)]
        for ends in product(intervals,repeat=3):
            window=[{i for i,x in enumerate(ends) if t in x} for t in range(3)]
            count,matched=evaluate({0,1,2},window)
            self.assertLessEqual(matched,count)
            self.assertEqual(count,sum(bool(x) for x in ends))

    def test_contrast(self):
        self.assertEqual(diff([0]*32)['p'],1.)
        a=diff([1,1,1,1,-1,0,1])
        self.assertEqual((a['wins'],a['losses'],a['ties']),(5,1,1))
        self.assertTrue(isclose(a['sign'],14/64))
        self.assertLess(a['ci'][0],0.)
        self.assertGreater(a['ci'][1],0.)
