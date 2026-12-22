import copy
import json
import os
import unittest

from moneypage import figures

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "snapshot.json")


def load():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def order(oid, status, freq, created, cents=100, currency="USD"):
    return {"id": oid, "status": status, "frequency": freq, "createdAt": created,
            "amount": {"valueInCents": cents, "currency": currency}}


def snap_with(orders=(), transactions=()):
    snap = load()
    snap["orders"] = list(orders)
    snap["transactions"] = list(transactions)
    return snap


class CameInTest(unittest.TestCase):
    def test_came_in_rows_and_total(self):
        snap = load()
        fig = figures.came_in(snap)
        expected = [t for t in snap["transactions"]
                    if t["type"] == "CREDIT" and t["kind"] == "CONTRIBUTION" and not t["isRefund"]]
        self.assertEqual(len(expected), 2)
        self.assertEqual([t["id"] for t in fig.rows], [t["id"] for t in expected])
        self.assertEqual(fig.total_cents, sum(t["amount"]["valueInCents"] for t in fig.rows))
        self.assertEqual(fig.total_cents, 1500)
        self.assertEqual(fig.source_url, "https://opencollective.com/webpack/transactions")

    def test_empty_snapshot(self):
        snap = snap_with()
        self.assertEqual(figures.came_in(snap).total_cents, 0)
        self.assertEqual(figures.fees(snap).rows, [])
        self.assertEqual(figures.promised(snap).total_cents, 0)


class FeesTest(unittest.TestCase):
    def test_fees_joined_by_group(self):
        snap = load()
        fig = figures.fees(snap)
        self.assertEqual(len(fig.rows), 2)
        for fee, contribution in fig.rows:
            self.assertEqual(fee["group"], contribution["group"])
            self.assertEqual(contribution["kind"], "CONTRIBUTION")
        self.assertEqual(fig.total_cents, sum(abs(f["amount"]["valueInCents"]) for f, _ in fig.rows))
        self.assertEqual(fig.total_cents, 109)
        self.assertNotIn("t5", [f["id"] for f, _ in fig.rows])
        self.assertEqual([t["id"] for t in figures.unmatched_fees(snap)], ["t5"])


class PromisedTest(unittest.TestCase):
    def test_promised_rows_and_multipliers(self):
        fig = figures.promised(load())
        self.assertEqual(fig.total_cents, sum(c for _, c in fig.rows))
        counted = {o["id"]: c for o, c in fig.rows}
        self.assertEqual(counted["o1"], 500 * 12)
        self.assertEqual(counted["o2"], 12000)
        for o, _ in fig.rows:
            if o["frequency"] != "ONETIME":
                self.assertEqual(o["status"], "ACTIVE")
        self.assertNotIn("o5", counted)
        self.assertNotIn("o10", counted)
        self.assertEqual(fig.definition, figures.PROMISED_DEFINITION)
        self.assertEqual(fig.source_url, "https://opencollective.com/webpack")

    def test_onetime_counts_whatever_status(self):
        snap = snap_with(orders=[
            order("p", "PAID", "ONETIME", "2026-03-01T00:00:00Z", 300),
            order("e", "ERROR", "ONETIME", "2026-04-01T00:00:00Z", 700),
            order("old", "PAID", "ONETIME", "2025-01-01T00:00:00Z", 900),
        ])
        fig = figures.promised(snap)
        self.assertEqual({o["id"]: c for o, c in fig.rows}, {"p": 300, "e": 700})
        self.assertEqual(fig.total_cents, 1000)

    def test_unknown_frequency_not_counted(self):
        snap = snap_with(orders=[order("w", "ACTIVE", "WEEKLY", "2026-03-01T00:00:00Z")])
        fig = figures.promised(snap)
        self.assertEqual(fig.rows, [])
        self.assertEqual(len(fig.rows_not_counted), 1)
        self.assertEqual(fig.rows_not_counted[0][0]["id"], "w")


class RefundTest(unittest.TestCase):
    def test_refund_listed_apart(self):
        snap = load()
        self.assertEqual([t["id"] for t in figures.refunds(snap)], ["t6"])
        self.assertNotIn("t6", [t["id"] for t in figures.came_in(snap).rows])


    def test_refunds_come_from_isrefund_only(self):
        snap = load()
        odd = copy.deepcopy(snap["transactions"][0])
        odd["id"] = "odd"
        odd["kind"] = "REFUND"
        odd["isRefund"] = False
        snap["transactions"].append(odd)
        self.assertEqual([t["id"] for t in figures.refunds(snap)], ["t6"])


class CurrencyTest(unittest.TestCase):
    def test_mismatch_raises_naming_row(self):
        snap = load()
        snap["transactions"] = [copy.deepcopy(snap["transactions"][0])]
        snap["transactions"][0]["id"] = "eur1"
        snap["transactions"][0]["amount"]["currency"] = "EUR"
        with self.assertRaises(ValueError) as cm:
            figures.came_in(snap)
        self.assertIn("eur1", str(cm.exception))

    def test_order_mismatch_raises(self):
        snap = snap_with(orders=[order("oe", "ACTIVE", "MONTHLY", "2026-01-01T00:00:00Z", currency="EUR")])
        with self.assertRaises(ValueError) as cm:
            figures.promised(snap)
        self.assertIn("oe", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
