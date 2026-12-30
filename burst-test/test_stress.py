"""A high-rate interval can leave reviews queued after receipt."""
import unittest
from unittest.mock import patch
import stress


class Scheduling(unittest.TestCase):
    @staticmethod
    def fixtures():
        # 20 decisions, one credit each at pairs 10 and 20, no overlap in the
        # two payment identities. A five-start worker needs 200 ms per job.
        rates = [280]*20+[80]*20
        attempts, decisions = [], []
        for j in range(1,21):
            end = 10.+j/100
            for h in (0,1):
                attempts.append(dict(hit=h if j in (10,20) else 1,
                                     index=len(attempts),sent=end-(2-h)*.001,
                                     observed=(end+.02 if h else end+6)))
            decisions.append(dict(index=2*j-1, end=end, sent=end-.001,
                                  alerts={k: j%10==0 for k in stress.METHODS}))
        return rates, attempts, decisions

    def test_service_and_rate(self):
        rates, a, d = self.fixtures()
        with patch.object(stress,"seconds",return_value=rates):
            r = stress.stream(9100,"flash","A",a,d)
        self.assertEqual(dict(r["events"]),dict(high=1,low=1))
        for c in r["methods"].values():
            self.assertEqual((c["peak"],c["alerts"],c["start"],c["high"],c["low"]),(2,2,1,1,1))

    def test_strict_receipt(self):
        rates, a, d = self.fixtures()
        a[19]["observed"]=d[9]["end"]
        with patch.object(stress,"seconds",return_value=rates):
            r = stress.stream(9100,"flash","A",a,d)
        self.assertEqual(r["methods"]["burst"]["start"],0)
        self.assertEqual(r["methods"]["burst"]["high"],0)

    def test_high_is_not_whole_surge(self):
        for seed in stress.SEEDS:
            for mode, n in (("flash",2800),("train",2080)):
                values = stress.seconds(seed,mode)
                self.assertEqual(sum(x>=260 for x in values[len(values)//3:]),n)
                self.assertEqual(values[::2],values[1::2])


if __name__ == "__main__":
    unittest.main()
