import os
import unittest

from moneypage import classify as C
from moneypage import snapshot

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "snapshot.json")


def act(t, day, who=None):
    return {"type": t, "createdAt": "2026-01-%02dT00:00:00Z" % day, "individualId": who}


def order(status, acts, frm="a", by="b", freq="MONTHLY"):
    return {"id": "o", "status": status, "frequency": freq, "fromAccountId": frm,
            "createdByAccountId": by, "activities": acts}


class RuleTests(unittest.TestCase):
    def test_both_failure_types(self):
        for t in C.FAILURES:
            a = act(t, 2)
            got = C.classify(order("CANCELLED", [act("ORDER_PROCESSED", 1), a]))
            self.assertEqual(got, (C.CHARGE_FAILED, [a]))
        a = act("PAYMENT_FAILED", 2)
        self.assertEqual(C.classify(order("PAUSED", [a]))[0], C.CHARGE_FAILED)

    def test_cancel_by_from_and_created_by(self):
        p = act("ORDER_PROCESSED", 1)
        for who in ("a", "b"):
            c = act("SUBSCRIPTION_CANCELED", 3, who)
            self.assertEqual(C.classify(order("CANCELLED", [p, c])), (C.CANCELLED_BY_CHOICE, [c, p]))

    def test_cancel_without_processed(self):
        c = act("SUBSCRIPTION_CANCELED", 3, "a")
        self.assertEqual(C.classify(order("CANCELLED", [c])), (C.CANCELLED_BY_CHOICE, [c]))

    def test_cancel_by_other_or_null_is_unknown(self):
        for who in ("zzz", None):
            c = act("SUBSCRIPTION_CANCELED", 3, who)
            self.assertEqual(C.classify(order("CANCELLED", [c])), (C.UNKNOWN, [c]))
        self.assertEqual(C.classify(order("CANCELLED", [], frm=None, by=None)), (C.UNKNOWN, []))
        c = act("SUBSCRIPTION_CANCELED", 3, None)
        self.assertEqual(C.classify(order("CANCELLED", [c], frm=None, by=None)), (C.UNKNOWN, [c]))

    def test_failure_after_processed_then_cancel(self):
        acts = [act("ORDER_PROCESSED", 1), act("PAYMENT_FAILED", 2), act("SUBSCRIPTION_CANCELED", 3, "a")]
        self.assertEqual(C.classify(order("CANCELLED", acts)), (C.UNKNOWN, [acts[2]]))

    def test_failure_before_processed_does_not_block(self):
        acts = [act("PAYMENT_FAILED", 1), act("ORDER_PROCESSED", 2), act("SUBSCRIPTION_CANCELED", 3, "a")]
        self.assertEqual(C.classify(order("CANCELLED", acts)), (C.CANCELLED_BY_CHOICE, [acts[2], acts[1]]))

    def test_failure_with_no_processed_blocks(self):
        acts = [act("PAYMENT_FAILED", 1), act("SUBSCRIPTION_CANCELED", 3, "a")]
        self.assertEqual(C.classify(order("CANCELLED", acts))[0], C.UNKNOWN)

    def test_paused(self):
        a = act("SUBSCRIPTION_PAUSED", 2)
        self.assertEqual(C.classify(order("PAUSED", [a])), (C.PAUSED, [a]))
        self.assertEqual(C.classify(order("PAUSED", [])), (C.UNKNOWN, []))
        c = act("SUBSCRIPTION_CANCELED", 2, "zzz")
        self.assertEqual(C.classify(order("PAUSED", [c])), (C.UNKNOWN, [c]))

    def test_cancelled_only_processed(self):
        p = act("ORDER_PROCESSED", 1)
        self.assertEqual(C.classify(order("CANCELLED", [p])), (C.UNKNOWN, [p]))

    def test_last_by_created_at_and_tie(self):
        late = act("PAYMENT_FAILED", 5)
        early = act("ORDER_PROCESSED", 1)
        self.assertEqual(C.classify(order("ERROR", [late, early])), (C.CHARGE_FAILED, [late]))
        t1, t2 = act("ORDER_PROCESSED", 4), act("PAYMENT_FAILED", 4)
        self.assertEqual(C.classify(order("ERROR", [t1, t2]))[0], C.CHARGE_FAILED)
        self.assertEqual(C.classify(order("ERROR", [t2, t1]))[0], C.UNKNOWN)

    def test_missing_created_at_is_oldest(self):
        odd = {"type": "PAYMENT_FAILED", "individualId": None}
        p = act("ORDER_PROCESSED", 1)
        self.assertEqual(C.classify(order("ERROR", [odd, p])), (C.UNKNOWN, [p]))
        self.assertEqual(C.classify(order("ERROR", [p, odd])), (C.UNKNOWN, [p]))
        self.assertEqual(C.classify(order("ERROR", [odd])), (C.CHARGE_FAILED, [odd]))


class StoppedTests(unittest.TestCase):
    def setUp(self):
        self.snap = snapshot.load(FIXTURE)
        self.res = C.stopped(self.snap)

    def test_counts_add_up_and_no_duplicates(self):
        expected = [o["id"] for o in self.snap["orders"]
                    if o["frequency"] != "ONETIME" and o["status"] in C.STOPPED_STATUSES]
        self.assertEqual(len(expected), 8)
        got = [o["id"] for c in self.res for o, _ in self.res[c]]
        self.assertEqual(sorted(got), sorted(expected))
        self.assertEqual(len(got), len(set(got)))

    def test_fixture_classes_and_used(self):
        ids = {c: [o["id"] for o, _ in v] for c, v in self.res.items()}
        self.assertEqual(ids[C.CHARGE_FAILED], ["o5", "o6"])
        self.assertEqual(ids[C.CANCELLED_BY_CHOICE], ["o7", "o8"])
        self.assertEqual(ids[C.PAUSED], ["o10"])
        self.assertEqual(ids[C.UNKNOWN], ["o9", "o11", "o12"])
        by = {o["id"]: used for v in self.res.values() for o, used in v}
        self.assertEqual([a["type"] for a in by["o5"]], ["PAYMENT_FAILED"])
        self.assertEqual([a["type"] for a in by["o7"]], ["SUBSCRIPTION_CANCELED"])
        self.assertEqual([a["type"] for a in by["o10"]], ["SUBSCRIPTION_PAUSED"])
        self.assertEqual(by["o11"], [])
        self.assertEqual([a["type"] for a in by["o12"]], ["ORDER_PROCESSED"])

    def test_active_and_onetime_never_in_result(self):
        got = {o["id"] for c in self.res for o, _ in self.res[c]}
        self.assertTrue({"o1", "o2", "o3", "o4"}.isdisjoint(got))
        self.assertTrue(got)


if __name__ == "__main__":
    unittest.main()
