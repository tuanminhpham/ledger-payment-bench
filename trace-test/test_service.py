from unittest import TestCase
from trace_schedule import SEEDS, RATES, schedule, service, plan
from service import choose, Buffer, METHODS
from collections import Counter


class Test(TestCase):
    def test_schedule(self):
        orders = Counter()
        for seed in SEEDS:
            for j,(mode,arm) in enumerate(plan(seed)):
                orders[arm,j,mode]+=1
                r=service(seed,mode)
                self.assertEqual(len(r),100)
                self.assertAlmostEqual(sum(1/x for x in r),20)
                self.assertEqual(len(schedule(seed,mode)[3]),RATES[mode]*30)
                self.assertEqual(schedule(seed,mode),schedule(seed,mode.replace('var','')))
        self.assertEqual(set(orders.values()),{4})

    def test_capacity(self):
        pool=[(2.,8,9.92),(1.,3,9.01)]
        self.assertEqual(choose(pool,5,10.,True),3)
        self.assertEqual(choose(pool,5,10.,False),8)
        self.assertEqual(choose([],5,10.,True),-1)

    def test_window(self):
        b=Buffer(900,1)
        b.add(0,.1,.2,[])
        b.add(1,1.,1.5,[])
        self.assertEqual(set(b.take(2.5,5).values()),{-1})
        b.add(2,2.52,2.6,[])
        self.assertEqual(b.take(2.75,5),dict.fromkeys(METHODS,2))
        self.assertEqual(set(b.take(2.95,5).values()),{-1})
