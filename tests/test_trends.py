"""The page's charts as data: each series adds up to the figure it splits."""

import json
import os
import re
import unittest
from fractions import Fraction

from moneypage import classify, figures, leak, page, trends
from tests.test_leak import HEADER, failed, order, tx

HERE = os.path.dirname(__file__)
FIXTURE = os.path.join(HERE, "fixtures", "snapshot.json")


def load():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def at(t, when):
    t["createdAt"] = when
    return t


class MonthsTest(unittest.TestCase):
    def test_every_month_the_period_touches(self):
        ms = trends.months({"header": HEADER})
        self.assertEqual(len(ms), 13)
        self.assertEqual((ms[0], ms[1], ms[-1]), ("2025-12", "2026-01", "2026-12"))


class MoneyByMonthTest(unittest.TestCase):
    def setUp(self):
        self.snap = {"header": HEADER, "orders": [], "transactions": [
            at(tx("c1", "CONTRIBUTION", "CREDIT", "g1", 1000), "2026-03-30T00:00:00Z"),
            at(tx("f1", "PAYMENT_PROCESSOR_FEE", "DEBIT", "g1", -100), "2026-04-01T00:00:00Z"),
            at(tx("c2", "CONTRIBUTION", "CREDIT", "g2", 500), "2026-04-15T00:00:00Z"),
        ]}

    def test_each_row_in_its_own_month(self):
        rows = {m: (c, f) for m, c, f in trends.money_by_month(self.snap)}
        self.assertEqual(rows["2026-03"], (1000, 0))
        self.assertEqual(rows["2026-04"], (500, 100))
        self.assertEqual(sum(c for c, _ in rows.values()), 1500)

    def test_fixture_months_add_up_to_the_figures(self):
        snap = load()
        rows = trends.money_by_month(snap)
        self.assertEqual(sum(c for _, c, _ in rows), figures.came_in(snap).total_cents)
        self.assertEqual(sum(f for _, _, f in rows), figures.fees(snap).total_cents)
        self.assertGreater(figures.fees(snap).total_cents, 0)


class StoppedByMonthTest(unittest.TestCase):
    def test_month_of_the_last_activity_and_class_sums(self):
        snap = {"header": HEADER, "transactions": [], "orders": [
            order("m", "ERROR", "MONTHLY", 1000, failed("2026-03-10T00:00:00Z")),
            order("y", "ERROR", "YEARLY", 1200, failed("2026-05-10T00:00:00Z")),
        ]}
        rows = dict(trends.stopped_by_month(snap))
        self.assertEqual(rows["2026-03"][classify.CHARGE_FAILED], 1000)
        self.assertEqual(rows["2026-05"][classify.CHARGE_FAILED], 100)
        self.assertEqual(rows["2026-04"][classify.CHARGE_FAILED], 0)

    def test_fixture_months_add_up_to_each_class(self):
        snap = load()
        sm = leak.stopped_monthly(snap)
        rows = trends.stopped_by_month(snap)
        self.assertGreater(sm.total_cents(), 0)
        for cls in classify.CLASSES:
            self.assertEqual(sum(v[cls] for _, v in rows), sm.class_cents(cls), cls)


class FeeBinsTest(unittest.TestCase):
    def test_bin_edges(self):
        self.assertEqual(trends._bin_of(Fraction(0)), (0, 5))
        self.assertEqual(trends._bin_of(Fraction(1, 20)), (0, 5))
        self.assertEqual(trends._bin_of(Fraction(1, 5)), (15, 20))
        self.assertEqual(trends._bin_of(Fraction(201, 1000)), (20, 30))
        self.assertEqual(trends._bin_of(Fraction(1, 2)), (30, 50))
        self.assertEqual(trends._bin_of(Fraction(3, 2)), (50, None))

    def test_bins_above_twenty_hold_exactly_the_fee_leak(self):
        snap = {"header": HEADER, "orders": [], "transactions": [
            tx("c0", "CONTRIBUTION", "CREDIT", "g0", 1000),
            tx("c20", "CONTRIBUTION", "CREDIT", "g20", 1000),
            tx("f20", "PAYMENT_PROCESSOR_FEE", "DEBIT", "g20", -200),
            tx("c30", "CONTRIBUTION", "CREDIT", "g30", 1000),
            tx("f30", "HOST_FEE", "DEBIT", "g30", -300),
        ]}
        bins = trends.fee_share_bins(snap)
        over = sum(n for lo, hi, n in bins if lo >= 20)
        self.assertEqual(over, len(leak.fee_leak(snap).over))
        self.assertEqual(over, 1)
        self.assertEqual(sum(n for _, _, n in bins), leak.fee_leak(snap).contributions)


class FeeBinAveragesTest(unittest.TestCase):
    def test_average_amount_per_bin(self):
        snap = {"header": HEADER, "orders": [], "transactions": [
            tx("a", "CONTRIBUTION", "CREDIT", "ga", 1000),
            tx("b", "CONTRIBUTION", "CREDIT", "gb", 3001),
            tx("c", "CONTRIBUTION", "CREDIT", "gc", 100),
            tx("fc", "HOST_FEE", "DEBIT", "gc", -40),
        ]}
        avgs = trends.fee_share_bin_averages(snap)
        self.assertEqual(avgs[0], 2000)
        self.assertEqual(avgs[5], 100)
        self.assertEqual(avgs[1], None)


class ChartsOnPageTest(unittest.TestCase):
    def setUp(self):
        self.snap = load()
        self.html = page.render(self.snap)

    def card(self, cid):
        m = re.search(r'<div class="figure" id="%s">(.*?)</svg></div>' % cid, self.html, re.S)
        self.assertIsNotNone(m, cid)
        return m.group(1)

    def test_one_segment_per_nonzero_value(self):
        rows = trends.money_by_month(self.snap)
        segs = sum((c - f > 0) + (f > 0) for _, c, f in rows)
        self.assertGreater(segs, 0)
        self.assertEqual(self.card("chart-money").count("<rect"), segs)
        rows = trends.stopped_by_month(self.snap)
        segs = sum(1 for _, v in rows for c in classify.CLASSES if v[c] > 0)
        self.assertGreaterEqual(segs, 4)
        self.assertEqual(self.card("chart-stopped").count("<rect"), segs)

    def test_fee_chart_marks_the_threshold(self):
        part = self.card("chart-fee-bins")
        self.assertEqual(part.count('class="threshold"'), 1)
        self.assertEqual(part.count("<rect"), sum(1 for _, _, n in trends.fee_share_bins(self.snap) if n))

    def chapter(self, sid):
        start = self.html.index('<section class="chapter')
        start = self.html.index('id="%s"' % sid, start)
        return self.html[start:self.html.index("</section>", start)]

    def test_chapters_restate_the_figures(self):
        sm = leak.stopped_monthly(self.snap)
        fl = leak.fee_leak(self.snap)
        cur = self.snap["header"]["currency"]
        came = figures.came_in(self.snap).total_cents
        fee = figures.fees(self.snap).total_cents
        fees = self.chapter("story-fees")
        self.assertIn("Of %s contributions, %s lost more than 20%% to fees"
                      % (page._count(fl.contributions), page._count(len(fl.over))), fees)
        self.assertIn("fees took %.1f%%." % (100.0 * fee / came), fees)
        self.assertIn('id="chart-fee-bins"', fees)
        self.assertIn(page.grouped(leak.recoverable_cents(sm), cur) + " per month",
                      self.chapter("story-failed"))
        self.assertIn('id="chart-stopped"', self.chapter("story-failed"))
        self.assertIn(page.grouped(sm.class_cents(classify.CANCELLED_BY_CHOICE), cur)
                      + " per month", self.chapter("story-cancelled"))
        for sid in ("story-fees", "story-failed", "story-cancelled"):
            self.assertIn("<b>On Stripe:</b>", self.chapter(sid))

    def fee_title(self, amounts_over, amounts_rest):
        txs = []
        for i, cents in enumerate(amounts_over):
            txs += [tx("o%d" % i, "CONTRIBUTION", "CREDIT", "go%d" % i, cents),
                    tx("of%d" % i, "HOST_FEE", "DEBIT", "go%d" % i, -cents // 2)]
        for i, cents in enumerate(amounts_rest):
            txs.append(tx("r%d" % i, "CONTRIBUTION", "CREDIT", "gr%d" % i, cents))
        snap = {"header": HEADER, "orders": [], "transactions": txs}
        return page._stories(snap, "USD")[0][3]

    def test_fee_title_follows_the_averages(self):
        self.assertEqual(self.fee_title([500], [5000]),
                         "Fees took the biggest share of the smallest contributions")
        self.assertEqual(self.fee_title([5000], [500]), "Where fees took more than a fifth")
        self.assertEqual(self.fee_title([1000], [1000]), "Where fees took more than a fifth")

    def test_fee_bins_label_counts_and_averages(self):
        part = self.card("chart-fee-bins")
        avgs = trends.fee_share_bin_averages(self.snap)
        cur = self.snap["header"]["currency"]
        shown = [a for a in avgs if a is not None]
        self.assertTrue(shown)
        for a in shown:
            self.assertIn(">avg %s<" % page.money(a, cur), part)
        for _lo, _hi, n in trends.fee_share_bins(self.snap):
            if n:
                self.assertIn(">%s<" % page._count(n), part)

    def test_axis_ticks_are_round(self):
        self.assertEqual(page._ticks(0), [0, 1])
        self.assertEqual(page._count(2555), "2,555")
        self.assertEqual(page._ticks(12.7), [0, 5, 10, 15])
        self.assertEqual(page._ticks(950), [0, 250, 500, 750, 1000])
        self.assertEqual(page._compact(12500), "12.5K")
        self.assertEqual(page._compact(950), "950")


if __name__ == "__main__":
    unittest.main()
