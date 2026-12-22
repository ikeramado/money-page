import copy
import json
import os
import re
import unittest
from html.parser import HTMLParser

from moneypage import classify, figures, leak, page

HERE = os.path.dirname(__file__)
FIXTURE = os.path.join(HERE, "fixtures", "snapshot.json")
API = os.path.join(HERE, "fixtures", "api_responses.json")
FIGURE_IDS = ("figure-came-in", "figure-fees", "figure-promised", "figure-stopped")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Collector(HTMLParser):
    """Text inside each details element (by id) and inside each li with data-order."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.by_id = {}
        self.by_order = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        kind, key = None, None
        if tag == "details" and a.get("id"):
            kind, key = "id", a["id"]
            self.by_id[key] = []
        elif tag == "li" and a.get("data-order"):
            kind, key = "order", a["data-order"]
            self.by_order[key] = []
        self.stack.append((tag, kind, key))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        for _, kind, key in self.stack:
            if kind == "id":
                self.by_id[key].append(data)
            elif kind == "order":
                self.by_order[key].append(data)


def parse(html):
    c = Collector()
    c.feed(html)
    return c


def has_word(text, word):
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(word), text) is not None


def money(cents):
    return "%s.%02d" % (format(cents // 100, ","), cents % 100)


def strip_tags(html):
    return re.sub(r"<[^>]*>", " ", html)


class PageTest(unittest.TestCase):
    def setUp(self):
        self.snap = load(FIXTURE)
        self.html = page.render(self.snap)
        self.parsed = parse(self.html)

    def text(self, did):
        return " ".join(self.parsed.by_id[did])

    def test_totals_and_rows_inside_their_details(self):
        came = figures.came_in(self.snap)
        fee = figures.fees(self.snap)
        prom = figures.promised(self.snap)
        groups = classify.stopped(self.snap)
        self.assertTrue(came.rows and fee.rows and prom.rows)
        self.assertIn(money(came.total_cents), self.text("figure-came-in"))
        self.assertIn(money(fee.total_cents), self.text("figure-fees"))
        self.assertIn(money(prom.total_cents), self.text("figure-promised"))
        for t in came.rows:
            self.assertTrue(has_word(self.text("figure-came-in"), t["id"]), t["id"])
        for f, _ in fee.rows:
            self.assertTrue(has_word(self.text("figure-fees"), f["id"]), f["id"])
        for o, _ in prom.rows:
            self.assertTrue(has_word(self.text("figure-promised"), o["id"]), o["id"])
        self.assertFalse(has_word(self.text("figure-came-in"), fee.rows[0][0]["id"]))
        total = sum(len(v) for v in groups.values())
        self.assertGreaterEqual(total, 5)
        self.assertIn("Stopped recurring: %s" % format(total, ","), self.text("figure-stopped"))
        for cls in classify.CLASSES:
            did = "stopped-" + cls.lower().replace("_", "-")
            self.assertIn("%s: %s" % (page.CLASS_TITLES[cls], format(len(groups[cls]), ",")), self.text(did))
            for o, _ in groups[cls]:
                self.assertTrue(has_word(self.text(did), o["id"]), (cls, o["id"]))
                self.assertTrue(has_word(self.text("figure-stopped"), o["id"]))

    def test_refunds_and_unmatched_fees_apart(self):
        others = figures.refunds(self.snap) + figures.unmatched_fees(self.snap)
        self.assertTrue(others)
        for did in FIGURE_IDS:
            for t in others:
                self.assertFalse(has_word(self.text(did), t["id"]), (did, t["id"]))
        for t in others:
            self.assertTrue(has_word(strip_tags(self.html), t["id"]), t["id"])

    def test_stopped_rows_show_only_used_activities(self):
        snap = copy.deepcopy(self.snap)
        extra = "COLLECTIVE_UPDATE_CREATED"
        new = {
            "id": "o99", "legacyId": 99, "status": "CANCELLED", "frequency": "MONTHLY",
            "createdAt": "2026-01-01T00:00:00Z",
            "amount": {"valueInCents": 500, "currency": "USD"},
            "fromAccountId": "a99", "createdByAccountId": "a99",
            "activities": [
                {"type": "ORDER_PROCESSED", "createdAt": "2026-02-01T00:00:00Z", "individualId": "a99"},
                {"type": extra, "createdAt": "2026-02-15T00:00:00Z", "individualId": None},
                {"type": "SUBSCRIPTION_CANCELED", "createdAt": "2026-03-01T00:00:00Z", "individualId": "a99"},
            ],
        }
        snap["orders"].append(new)
        parsed = parse(page.render(snap))
        groups = classify.stopped(snap)
        types = {a["type"] for o in snap["orders"] for a in o["activities"]}
        checked = 0
        for cls in classify.CLASSES:
            for o, used in groups[cls]:
                row = " ".join(parsed.by_order[o["id"]])
                used_types = {a["type"] for a in used}
                for t in used_types:
                    self.assertIn(t, row)
                for t in types - used_types:
                    self.assertFalse(has_word(row, t), (o["id"], t))
                checked += 1
        self.assertGreaterEqual(checked, 6)
        self.assertEqual(len(new["activities"]), 3)
        row99 = " ".join(parsed.by_order["o99"])
        self.assertIn("SUBSCRIPTION_CANCELED", row99)
        self.assertIn("ORDER_PROCESSED", row99)
        self.assertNotIn(extra, row99)

    def test_source_date_links_definition_and_no_private_data(self):
        html = self.html
        self.assertIn("Open Collective", html)
        self.assertIn(self.snap["header"]["fetched_at"][:10], html)
        self.assertIn(figures.PROMISED_DEFINITION, html)
        for did in FIGURE_IDS + ("leak-fee-share", "leak-stopped-monthly"):
            self.assertIn("https://opencollective.com/", self.text_with_links(did))
        coll = self.snap["header"]["collective"]
        self.assertIn("https://opencollective.com/%s/transactions" % coll,
                      self.text_with_links("leak-fee-share"))
        self.assertIn("https://opencollective.com/%s/manage/orders" % coll,
                      self.text_with_links("leak-stopped-monthly"))
        names = []

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k in ("name", "slug") and isinstance(v, str):
                        names.append(v)
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)

        walk(load(API))
        self.assertTrue(names)
        for n in names:
            self.assertNotIn(n, html)
        ids = set()
        for o in self.snap["orders"]:
            ids.update([o["fromAccountId"], o["createdByAccountId"]])
            ids.update(a["individualId"] for a in o["activities"] if a["individualId"])
        self.assertTrue(ids)
        text = strip_tags(html)
        for i in ids:
            self.assertFalse(has_word(text, i), i)
        self.assertNotIn("<script", html)

    def text_with_links(self, did):
        match = re.search(r'<details id="%s">(.*?)<details|<details id="%s">(.*?)</details>' % (did, did),
                          self.html, re.S)
        part = match.group(1) or match.group(2)
        return " ".join(re.findall(r'href="([^"]*)"', part))

    def test_escapes_values(self):
        snap = copy.deepcopy(self.snap)
        last = [o for o in snap["orders"] if o["id"] == "o12"][0]
        last["activities"][0]["type"] = "<i>x</i>"
        out = page.render(snap)
        self.assertNotIn("<i>x</i>", out)
        self.assertIn("&lt;i&gt;x&lt;/i&gt;", out)


class CurrencyTest(unittest.TestCase):
    """A row in another currency stops the build, even one that enters no figure."""

    def setUp(self):
        self.snap = load(FIXTURE)
        self.assertEqual(self.snap["header"]["currency"], "USD")
        self.assertTrue(page.render(self.snap))

    def test_refund_in_another_currency_stops_the_build(self):
        refunds = [t for t in self.snap["transactions"] if t["isRefund"]]
        self.assertTrue(refunds)
        refunds[0]["amount"]["currency"] = "EUR"
        with self.assertRaises(ValueError) as cm:
            page.render(self.snap)
        self.assertIn(str(refunds[0]["id"]), str(cm.exception))

    def test_stopped_order_in_another_currency_stops_the_build(self):
        empty = [o for o in self.snap["orders"]
                 if classify.is_stopped(o) and not o["activities"]]
        self.assertTrue(empty)
        empty[0]["amount"]["currency"] = "EUR"
        with self.assertRaises(ValueError) as cm:
            page.render(self.snap)
        self.assertIn(str(empty[0]["id"]), str(cm.exception))


class OverviewTest(unittest.TestCase):
    """The styled overview: tiles and bars restate the figures, with no external asset."""

    def setUp(self):
        self.snap = load(FIXTURE)
        self.html = page.render(self.snap)
        self.cur = self.snap["header"]["currency"]

    def test_grouped_rounds_and_separates_thousands(self):
        self.assertEqual(page.grouped(12296114, "USD"), "122,961 USD")
        self.assertEqual(page.grouped(150, "USD"), "2 USD")
        self.assertEqual(page.grouped(-149, "USD"), "-1 USD")

    def tiles(self):
        found = re.findall(
            r'<li class="tile(?: leak)?"><div class="label">(.*?)</div><div class="value">(.*?)</div>',
            self.html)
        return dict(found)

    def test_tiles_equal_the_figures(self):
        tiles = self.tiles()
        self.assertEqual(len(tiles), 6)
        sm = leak.stopped_monthly(self.snap)
        fl = leak.fee_leak(self.snap)
        self.assertEqual(tiles["Promised"],
                         page.grouped(figures.promised(self.snap).total_cents, self.cur))
        self.assertEqual(tiles["Came in"],
                         page.grouped(figures.came_in(self.snap).total_cents, self.cur))
        self.assertEqual(tiles["Lost to fees"],
                         page.grouped(figures.fees(self.snap).total_cents, self.cur))
        self.assertEqual(tiles["Stopped arriving"],
                         page.grouped(sm.total_cents(), self.cur) + " /mo")
        self.assertEqual(tiles["From failed charges"],
                         page.grouped(leak.recoverable_cents(sm), self.cur) + " /mo")
        self.assertEqual(tiles["Over 20% lost to fees"],
                         "%s of %s" % (page._count(len(fl.over)), page._count(fl.contributions)))

    def bar(self, label):
        m = re.search(r'<div class="bar" role="img" aria-label="%s">(.*?)</div>'
                      % re.escape(label), self.html)
        self.assertIsNotNone(m, label)
        return [int(w) for w in re.findall(r"flex: (\d+) 1 0", m.group(1))]

    def test_fee_bar_splits_what_came_in(self):
        came = figures.came_in(self.snap).total_cents
        fee = figures.fees(self.snap).total_cents
        self.assertGreater(fee, 0)
        self.assertEqual(self.bar("Where the money that came in went"), [came - fee, fee])

    def test_stopped_bar_splits_by_class(self):
        sm = leak.stopped_monthly(self.snap)
        widths = self.bar("Why monthly money stopped arriving")
        expected = [sm.class_cents(c) for c in classify.CLASSES if sm.class_cents(c) > 0]
        self.assertGreaterEqual(len(expected), 2)
        self.assertEqual(widths, expected)

    def test_overview_comes_after_the_headline_and_before_the_details(self):
        i = self.html.index('<p id="headline">')
        j = self.html.index('<ul class="tiles">')
        self.assertLess(i, j)
        self.assertLess(j, self.html.index("<details"))

    def test_styled_without_any_external_asset(self):
        self.assertIn("<style>", self.html)
        self.assertNotIn("<script", self.html)
        self.assertIsNone(re.search(r'<link\b|\ssrc=|@import|url\(', self.html))


if __name__ == "__main__":
    unittest.main()
