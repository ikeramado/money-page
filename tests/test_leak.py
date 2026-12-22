"""Where the money slips away: C15, C16 and C17 of docs/criteria.md."""

import json
import os
import re
import unittest
from fractions import Fraction

from moneypage import classify, figures, leak, page

HERE = os.path.dirname(__file__)
FIXTURE = os.path.join(HERE, "fixtures", "snapshot.json")

HEADER = {
    "endpoint": "https://api.opencollective.com/graphql/v2",
    "collective": "webpack",
    "fetched_at": "2026-12-01T00:00:00Z",
    "period": {"from": "2025-12-01T00:00:00Z", "to": "2026-12-01T00:00:00Z"},
    "currency": "USD",
    "queries": {},
}


def tx(tid, kind, ttype, group, cents):
    return {"id": tid, "kind": kind, "type": ttype, "group": group, "isRefund": False,
            "createdAt": "2026-06-01T00:00:00Z",
            "amount": {"valueInCents": cents, "currency": "USD"}}


def order(oid, status, frequency, cents, activities):
    return {"id": oid, "legacyId": 1, "status": status, "frequency": frequency,
            "createdAt": "2025-01-01T00:00:00Z",
            "amount": {"valueInCents": cents, "currency": "USD"},
            "fromAccountId": "a", "createdByAccountId": "a", "activities": activities}


def failed(at):
    return [{"type": "PAYMENT_FAILED", "createdAt": at, "individualId": None}]


class FeeShareTest(unittest.TestCase):
    """C16: only a share above 20% counts; exactly 20% does not."""

    def setUp(self):
        self.snap = {"header": HEADER, "orders": [], "transactions": [
            tx("c0", "CONTRIBUTION", "CREDIT", "g0", 1000),          # 0%
            tx("c20", "CONTRIBUTION", "CREDIT", "g20", 1000),        # exactly 20%
            tx("f20", "PAYMENT_PROCESSOR_FEE", "DEBIT", "g20", -200),
            tx("c30", "CONTRIBUTION", "CREDIT", "g30", 1000),        # 30%, two fees
            tx("f30a", "PAYMENT_PROCESSOR_FEE", "DEBIT", "g30", -100),
            tx("f30b", "HOST_FEE", "DEBIT", "g30", -200),
            tx("czero", "CONTRIBUTION", "CREDIT", "gz", 0),          # amount 0: no share
            tx("fzero", "HOST_FEE", "DEBIT", "gz", -50),
        ]}

    def test_shares_sum_every_fee_of_the_group(self):
        shares = {s.contribution["id"]: s for s in leak.fee_shares(self.snap)}
        self.assertEqual(len(shares), 3)
        self.assertNotIn("czero", shares)
        self.assertEqual(shares["c0"].share, 0)
        self.assertEqual(shares["c20"].share, Fraction(1, 5))
        self.assertEqual(shares["c30"].fee_cents, 300)
        self.assertEqual(shares["c30"].share, Fraction(3, 10))

    def test_only_above_twenty_percent_counts(self):
        fl = leak.fee_leak(self.snap)
        self.assertEqual(fl.contributions, 3)
        self.assertEqual([s.contribution["id"] for s in fl.over], ["c30"])
        self.assertEqual(fl.fees_cents, 300)
        self.assertEqual(fl.fees_cents, sum(s.fee_cents for s in fl.over))


class StoppedMonthlyTest(unittest.TestCase):
    """C17: monthly amounts by frequency, in-period only, empty history not counted."""

    def setUp(self):
        self.snap = {"header": HEADER, "transactions": [], "orders": [
            order("m", "ERROR", "MONTHLY", 1000, failed("2026-05-01T00:00:00Z")),
            order("q", "ERROR", "QUARTERLY", 1000, failed("2026-05-01T00:00:00Z")),
            order("y", "ERROR", "YEARLY", 1000, failed("2026-05-01T00:00:00Z")),
            order("before", "ERROR", "MONTHLY", 9900, failed("2025-06-01T00:00:00Z")),
            order("empty", "PAUSED", "MONTHLY", 7700, []),
            order("chosen", "CANCELLED", "MONTHLY", 500, [
                {"type": "SUBSCRIPTION_CANCELED", "createdAt": "2026-07-01T00:00:00Z",
                 "individualId": "a"}]),
            order("active", "ACTIVE", "MONTHLY", 4400, failed("2026-05-01T00:00:00Z")),
        ]}
        self.sm = leak.stopped_monthly(self.snap)

    def test_monthly_amount_by_frequency_rounded_down(self):
        rows = {o["id"]: c for o, c in self.sm.by_class[classify.CHARGE_FAILED]}
        self.assertEqual(rows, {"m": 1000, "q": 333, "y": 83})

    def test_split_by_class_and_recoverable_is_charge_failed(self):
        self.assertEqual(self.sm.class_cents(classify.CHARGE_FAILED), 1416)
        self.assertEqual(self.sm.class_cents(classify.CANCELLED_BY_CHOICE), 500)
        self.assertEqual(self.sm.total_cents(), 1916)
        self.assertEqual(leak.recoverable_cents(self.sm), 1416)

    def test_before_period_and_empty_history_are_not_counted(self):
        counted = {o["id"] for rows in self.sm.by_class.values() for o, _ in rows}
        self.assertNotIn("before", counted)
        self.assertNotIn("empty", counted)
        self.assertNotIn("active", counted)
        self.assertEqual([o["id"] for o, _ in self.sm.not_counted], ["empty"])


class HeadlineTest(unittest.TestCase):
    """C15: the headline holds each figure's total, equal to its own section."""

    def setUp(self):
        with open(FIXTURE, encoding="utf-8") as f:
            self.snap = json.load(f)
        self.html = page.render(self.snap)

    def test_headline_comes_first_and_matches_each_figure(self):
        m = re.search(r'<p id="headline"><strong>(.*?)</strong></p>', self.html)
        self.assertIsNotNone(m)
        self.assertLess(m.start(), self.html.index("<details"))
        text = m.group(1)
        cur = self.snap["header"]["currency"]
        sm = leak.stopped_monthly(self.snap)
        self.assertGreater(sm.total_cents(), 0)
        expected = [
            figures.promised(self.snap).total_cents,
            figures.came_in(self.snap).total_cents,
            figures.fees(self.snap).total_cents,
            sm.total_cents(),
            leak.recoverable_cents(sm),
        ]
        amounts = re.findall(r"-?\d{1,3}(?:,\d{3})*\.\d\d " + cur, text)
        self.assertEqual(len(amounts), 5)
        self.assertEqual(amounts, [page.money(c, cur) for c in expected])

    def test_money_groups_thousands(self):
        self.assertEqual(page.money(123456789, "USD"), "1,234,567.89 USD")
        self.assertEqual(page.money(-100000, "USD"), "-1,000.00 USD")
        self.assertEqual(page.money(99999, "USD"), "999.99 USD")

    def test_each_headline_number_equals_its_section(self):
        cur = self.snap["header"]["currency"]
        sm = leak.stopped_monthly(self.snap)
        self.assertIn("Came in: %s" % page.money(figures.came_in(self.snap).total_cents, cur), self.html)
        self.assertIn("Fees: %s" % page.money(figures.fees(self.snap).total_cents, cur), self.html)
        self.assertIn("Promised: %s" % page.money(figures.promised(self.snap).total_cents, cur), self.html)
        self.assertIn("Stopped arriving: %s per month, %s of it from failed charges" % (
            page.money(sm.total_cents(), cur), page.money(leak.recoverable_cents(sm), cur)), self.html)

    def test_fee_share_section_lists_exactly_the_counted_rows(self):
        fl = leak.fee_leak(self.snap)
        self.assertIn("Lost more than 20%% to fees: %s of %s contributions" % (
            page._count(len(fl.over)), page._count(fl.contributions)), self.html)
        sec = re.search(r'<details id="leak-fee-share">(.*?)</details>', self.html, re.S).group(1)
        self.assertEqual(sec.count("<li>"), len(fl.over))


class FeeShareRowsTest(unittest.TestCase):
    """C16: the count and fee sum match the listed rows."""

    def setUp(self):
        snap = {"header": HEADER, "orders": [], "transactions": [
            tx("c30", "CONTRIBUTION", "CREDIT", "g30", 1000),
            tx("f30a", "PAYMENT_PROCESSOR_FEE", "DEBIT", "g30", -100),
            tx("f30b", "HOST_FEE", "DEBIT", "g30", -200),
            tx("c50", "CONTRIBUTION", "CREDIT", "g50", 2000),
            tx("f50", "HOST_FEE", "DEBIT", "g50", -1005),
            tx("c10", "CONTRIBUTION", "CREDIT", "g10", 1000),
            tx("f10", "HOST_FEE", "DEBIT", "g10", -100),
        ]}
        self.html = page.render(snap)

    def test_fee_summary_equals_fees_in_listed_rows(self):
        cur = "USD"
        sec = re.search(r'<details id="leak-fee-share">(.*?)</details>', self.html, re.S).group(1)
        summary = re.search(r"<summary>(.*?)</summary>", sec, re.S).group(1)
        m = re.search(r"(\d+) of (\d+) contributions, (-?\d+)\.(\d\d) " + cur + " in fees", summary)
        self.assertIsNotNone(m)
        summary_cents = int(m.group(3)) * 100 + int(m.group(4))
        rows = re.findall(r"<li>(.*?)</li>", sec, re.S)
        self.assertGreater(len(rows), 0)
        self.assertEqual(int(m.group(1)), len(rows))
        row_fees = [re.search(r"fees (\d+)\.(\d\d) " + cur, r) for r in rows]
        self.assertNotIn(None, row_fees)
        self.assertEqual(summary_cents, sum(int(f.group(1)) * 100 + int(f.group(2)) for f in row_fees))


if __name__ == "__main__":
    unittest.main()
