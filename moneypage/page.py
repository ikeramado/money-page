"""Render the snapshot as one static HTML page: no script, no external asset."""

from html import escape

from datetime import datetime

from moneypage import classify, figures, leak, trends

TITLE = "Money that slips away"

CLASS_TITLES = {
    classify.CHARGE_FAILED: "Charge failed",
    classify.CANCELLED_BY_CHOICE: "Cancelled by choice",
    classify.PAUSED: "Paused",
    classify.UNKNOWN: "Unknown",
}

STOPPED_DEFINITION = (
    "Stopped recurring orders are recurring orders whose status is no longer active, "
    "split by the activities they recorded."
)


def money(cents, currency):
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return "%s%d.%02d %s" % (sign, cents // 100, cents % 100, currency)


def grouped(cents, currency):
    """An amount rounded to whole units with thousands separators: 122,961 USD."""
    units = (abs(cents) + 50) // 100
    return "%s%s %s" % ("-" if cents < 0 else "", format(units, ","), currency)


def _e(value):
    return escape(str(value), quote=True)


def _link(url):
    return '<a href="%s">Source on opencollective.com</a>' % _e(url)


def _tx_text(t, currency):
    return "%s · %s · %s · %s · %s" % (
        _e(t["id"]), _e(t["kind"]), _e(t["type"]), _e(t["createdAt"]),
        _e(money(t["amount"]["valueInCents"], currency)),
    )


def _tx_row(t, currency):
    return "<li>%s</li>" % _tx_text(t, currency)


def _order_text(o, currency):
    return "%s · %s · %s · created %s · %s" % (
        _e(o["id"]), _e(o["status"]), _e(o["frequency"]), _e(o["createdAt"]),
        _e(money(o["amount"]["valueInCents"], currency)),
    )


def _details(did, summary, body):
    return '<details id="%s"><summary>%s</summary>\n%s\n</details>' % (did, summary, body)


def _ul(items):
    if not items:
        return "<p>No rows.</p>"
    return "<ul>\n%s\n</ul>" % "\n".join(items)


def _simple_figure(did, title, fig, rows_html):
    summary = "%s: %s (%d rows)" % (_e(title), _e(money(fig.total_cents, fig.currency)), len(fig.rows))
    body = "<p>%s</p>\n<p>%s</p>\n%s" % (_e(fig.definition), _link(fig.source_url), _ul(rows_html))
    return _details(did, summary, body)


def _stopped_figure(snap, cur):
    groups = classify.stopped(snap)
    total = sum(len(v) for v in groups.values())
    inner = []
    for cls in classify.CLASSES:
        items = []
        for o, used in groups[cls]:
            acts = "; ".join(
                "%s %s" % (_e(a.get("type")), _e(a.get("createdAt") or "no date")) for a in used
            )
            items.append('<li data-order="%s">%s · activities used: %s</li>' % (
                _e(o["id"]), _order_text(o, cur), acts or "none"))
        inner.append(_details("stopped-" + cls.lower().replace("_", "-"),
                              "%s: %d" % (_e(CLASS_TITLES[cls]), len(groups[cls])), _ul(items)))
    url = "https://opencollective.com/%s/manage/orders" % snap["header"]["collective"]
    body = "<p>%s</p>\n<p>%s</p>\n%s" % (_e(STOPPED_DEFINITION), _link(url), "\n".join(inner))
    return _details("figure-stopped", "Stopped recurring: %d" % total, body)


def _percent(share):
    return "%.1f%%" % (float(share) * 100)


def _fee_share_section(fl, cur, snap):
    items = [
        "<li>%s · fees %s · share %s</li>" % (
            _tx_text(s.contribution, cur), _e(money(s.fee_cents, cur)), _e(_percent(s.share)))
        for s in fl.over
    ]
    summary = "Lost more than 20%% to fees: %d of %d contributions, %s in fees" % (
        len(fl.over), fl.contributions, _e(money(fl.fees_cents, cur)))
    url = "https://opencollective.com/%s/transactions" % snap["header"]["collective"]
    body = "<p>%s</p>\n<p>%s</p>\n%s" % (_e(leak.FEE_SHARE_DEFINITION), _link(url), _ul(items))
    return _details("leak-fee-share", summary, body)


def _stopped_monthly_section(sm, cur, snap):
    inner = []
    for cls in classify.CLASSES:
        items = [
            "<li>%s · per month %s</li>" % (_order_text(o, cur), _e(money(c, cur)))
            for o, c in sm.by_class[cls]
        ]
        inner.append(_details(
            "monthly-" + cls.lower().replace("_", "-"),
            "%s: %s per month" % (_e(CLASS_TITLES[cls]), _e(money(sm.class_cents(cls), cur))),
            _ul(items)))
    not_counted = "<h3>Listed, not counted</h3>\n" + _ul([
        "<li>%s · %s</li>" % (_order_text(o, cur), _e(why)) for o, why in sm.not_counted
    ])
    summary = "Stopped arriving: %s per month, %s of it from failed charges" % (
        _e(money(sm.total_cents(), cur)), _e(money(leak.recoverable_cents(sm), cur)))
    url = "https://opencollective.com/%s/manage/orders" % snap["header"]["collective"]
    body = "<p>%s</p>\n<p>%s</p>\n%s\n%s" % (
        _e(leak.STOPPED_MONTHLY_DEFINITION), _link(url), "\n".join(inner), not_counted)
    return _details("leak-stopped-monthly", summary, body)


def headline(snap):
    """The page's first line: where the money slipped away over the period."""
    cur = snap["header"]["currency"]
    sm = leak.stopped_monthly(snap)
    return (
        "Over the period: %s promised, %s came in, %s lost to fees, and %s per month "
        "stopped arriving, %s of it from failed charges, money that may still be recoverable."
    ) % (
        money(figures.promised(snap).total_cents, cur),
        money(figures.came_in(snap).total_cents, cur),
        money(figures.fees(snap).total_cents, cur),
        money(sm.total_cents(), cur),
        money(leak.recoverable_cents(sm), cur),
    )


STYLE = """
:root {
  color-scheme: light;
  --bg: #f4f5f7; --surface: #ffffff; --surface-2: #f7f7f8; --line: #e3e4e8;
  --text: #16181d; --text-2: #5f636d; --grid: #ebecef; --muted: #c3c6cd;
  --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600;
  --accent: #257de0;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --bg: #111214; --surface: #1a1b1e; --surface-2: #212226; --line: #2d2f34;
    --text: #eeeff1; --text-2: #9a9da5; --grid: #26282c; --muted: #50535a;
    --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05;
    --accent: #338ced;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 15px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  -webkit-font-smoothing: antialiased;
}
.topbar { background: var(--surface); border-bottom: 1px solid var(--line); }
.topbar div { max-width: 72rem; margin: 0 auto; padding: .8rem 1.25rem; display: flex;
  align-items: center; gap: .6rem; font-weight: 600; }
.topbar .dot { width: .7rem; height: .7rem; border-radius: 50%;
  background: linear-gradient(135deg, var(--s1), var(--s2)); }
.topbar .pill { margin-left: auto; font-weight: 500; font-size: .8rem; color: var(--text-2);
  border: 1px solid var(--line); border-radius: 999px; padding: .15rem .7rem; }
main { max-width: 72rem; margin: 0 auto; padding: 2.5rem 1.25rem 4rem; }
h1 { font-size: 2.1rem; line-height: 1.15; margin: 0 0 .4rem; letter-spacing: -.02em; }
h2 { font-size: 1.2rem; margin: 3rem 0 .35rem; letter-spacing: -.01em; }
.lead { color: var(--text-2); margin: 0 0 1.25rem; max-width: 44rem; }
.meta { color: var(--text-2); font-size: .82rem; margin: 0 0 1.75rem; }
#headline { font-size: 1.12rem; line-height: 1.55; max-width: 50rem; margin: 0 0 1.75rem;
  background: var(--surface); border: 1px solid var(--line); border-left: 4px solid var(--s2);
  border-radius: 12px; padding: 1rem 1.25rem; }
#headline strong { font-weight: 500; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(10.5rem, 1fr));
  gap: .75rem; margin: 0 0 1rem; padding: 0; list-style: none; }
.tile, .card { background: var(--surface); border: 1px solid var(--line); border-radius: 14px;
  box-shadow: 0 1px 2px rgba(16, 24, 40, .04); }
.tile { padding: 1rem 1.1rem; }
.tile .label { color: var(--text-2); font-size: .8rem; }
.tile .value { font-size: 1.45rem; font-weight: 650; font-variant-numeric: tabular-nums;
  margin-top: .2rem; letter-spacing: -.01em; }
.tile .note { color: var(--text-2); font-size: .76rem; margin-top: .2rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(26rem, 1fr)); gap: .75rem; }
.card { padding: 1.1rem 1.25rem 1rem; margin: 0 0 .75rem; }
.grid .card { margin: 0; }
.card .label { font-weight: 600; margin-bottom: .2rem; }
.card .sub { color: var(--text-2); font-size: .82rem; margin: 0 0 .75rem; }
.card svg { display: block; width: 100%; height: auto; overflow: visible; }
svg text { fill: var(--text-2); font: 11px system-ui, sans-serif; }
svg .gridline { stroke: var(--grid); stroke-width: 1; }
svg .threshold { stroke: var(--text); stroke-width: 1.5; stroke-dasharray: 4 3; }
svg rect { stroke: var(--surface); stroke-width: 1; }
.bar { display: flex; gap: 2px; height: 28px; margin: .25rem 0 .6rem; }
.bar span { display: block; border-radius: 4px; min-width: 0; }
.legend { display: flex; flex-wrap: wrap; gap: .3rem 1.1rem; margin: 0 0 .6rem; padding: 0;
  list-style: none; font-size: .82rem; }
.legend li::before { content: ""; display: inline-block; width: .65rem; height: .65rem;
  border-radius: 3px; margin-right: .4rem; vertical-align: -.03rem; background: var(--c); }
.legend .amount { color: var(--text-2); font-variant-numeric: tabular-nums; }
.story { display: grid; grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr)); gap: .75rem; }
.story .card { margin: 0; border-top: 3px solid var(--c); }
.story .big { font-size: 1.6rem; font-weight: 650; letter-spacing: -.01em;
  font-variant-numeric: tabular-nums; }
.story h3 { margin: .2rem 0 .4rem; font-size: 1rem; }
.story p { color: var(--text-2); font-size: .88rem; margin: 0 0 .5rem; }
.story .do { color: var(--text); }
details { border: 1px solid var(--line); border-radius: 12px; margin: 0 0 .6rem;
  background: var(--surface); }
details details { border-radius: 8px; margin: .5rem 0; background: var(--surface-2); }
summary { cursor: pointer; padding: .8rem 1.1rem; font-weight: 600; list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "\\25B8"; display: inline-block; width: 1.1rem; color: var(--text-2);
  transition: transform .15s; }
details[open] > summary::before { transform: rotate(90deg); }
details > :not(summary) { margin-left: 1.1rem; margin-right: 1.1rem; }
details > :last-child { margin-bottom: 1rem; }
details p { color: var(--text-2); font-size: .88rem; max-width: 48rem; }
a { color: var(--accent); }
ul { margin: 0; padding: 0; }
details ul, main > ul { list-style: none; max-height: 24rem; overflow: auto;
  border: 1px solid var(--line); border-radius: 8px; background: var(--surface);
  font: 12px/1.6 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
details li, main > ul li { padding: .2rem .65rem; border-bottom: 1px solid var(--line);
  overflow-wrap: anywhere; }
details li:nth-child(even), main > ul li:nth-child(even) { background: var(--surface-2); }
h3 { font-size: 1rem; margin: 1.25rem 0 .5rem; }
footer { color: var(--text-2); font-size: .8rem; margin-top: 3rem; padding-top: 1rem;
  border-top: 1px solid var(--line); }
"""

CLASS_COLOURS = {
    classify.CHARGE_FAILED: "--s2",
    classify.CANCELLED_BY_CHOICE: "--s1",
    classify.PAUSED: "--s3",
    classify.UNKNOWN: "--s4",
}


def _count(n):
    return format(n, ",")


def _tile(label, value, note=""):
    note_html = '<div class="note">%s</div>' % _e(note) if note else ""
    return '<li class="tile"><div class="label">%s</div><div class="value">%s</div>%s</li>' % (
        _e(label), _e(value), note_html)


def _share(part, whole):
    return "%.1f%%" % (100.0 * part / whole) if whole else "0.0%"


def _legend(items):
    """items: (name, colour variable, text after the name or "")."""
    return '<ul class="legend">%s</ul>' % "".join(
        '<li style="--c: var(%s)">%s%s</li>' % (
            var, _e(name), ' <span class="amount">%s</span>' % _e(extra) if extra else "")
        for name, var, extra in items)


def _bar(label, parts, cur):
    """A segmented bar of one whole: parts are (name, cents, colour variable)."""
    parts = [(n, c, v) for n, c, v in parts if c > 0]
    whole = sum(c for _, c, _ in parts)
    blocks = []
    for name, cents, var in parts:
        tip = "%s: %s (%s)" % (name, money(cents, cur), _share(cents, whole))
        blocks.append('<span style="flex: %d 1 0; background: var(%s)" title="%s"></span>' % (
            cents, var, _e(tip)))
    legend = _legend([(n, v, "%s · %s" % (grouped(c, cur), _share(c, whole)))
                      for n, c, v in parts])
    return (
        '<div class="card"><div class="label">%s</div>'
        '<div class="bar" role="img" aria-label="%s">%s</div>%s</div>'
    ) % (_e(label), _e(label), "".join(blocks), legend)


def _compact(units):
    """An axis label: 0, 950, 1.2K, 12K, 1.5M."""
    units = float(units)
    for div, suffix in ((1e6, "M"), (1e3, "K")):
        if abs(units) >= div:
            v = units / div
            return ("%.1f" % v).rstrip("0").rstrip(".") + suffix
    return ("%.1f" % units).rstrip("0").rstrip(".")


def _ticks(top):
    """Up to five round tick values from 0 to at least `top`."""
    if top <= 0:
        return [0, 1]
    mag = 10 ** (len(str(int(top))) - 1)
    for mult in (0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10):
        step = mag * mult
        if step > 0 and top / step <= 4:
            n = -(-top // step)
            return [step * k for k in range(int(n) + 1)]
    return [0, top]


def _month_label(key, first):
    d = datetime.strptime(key, "%Y-%m")
    return d.strftime("%b %y") if first or d.month == 1 else d.strftime("%b")


def _stacked_chart(aria, labels, tips, series, scale=1, threshold_after=None):
    """An SVG column chart. series: (name, colour variable, values); one column per label.

    Values are divided by `scale` for the axis. Each segment carries a <title> for hover.
    """
    w, h, left, right, top, bottom = 720, 250, 46, 6, 10, 26
    pw, ph = w - left - right, h - top - bottom
    n = len(labels)
    totals = [sum(s[2][i] for s in series) for i in range(n)]
    ticks = _ticks(max(totals) / scale if totals else 0)
    ymax = ticks[-1] * scale
    slot = pw / n if n else pw
    bw = min(slot * 0.64, 44)
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="%s">' % (w, h, _e(aria))]
    for v in ticks:
        y = top + ph - (v * scale / ymax) * ph
        out.append('<line class="gridline" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (
            left, w - right, y, y))
        out.append('<text x="%d" y="%.1f" text-anchor="end">%s</text>' % (
            left - 8, y + 4, _e(_compact(v))))
    for i in range(n):
        x = left + slot * i + (slot - bw) / 2
        base = top + ph
        for name, var, values in series:
            v = values[i]
            if v <= 0:
                continue
            hgt = v / ymax * ph
            base -= hgt
            out.append(
                '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" '
                'style="fill: var(%s)"><title>%s</title></rect>' % (
                    x, base, bw, hgt, var, _e("%s · %s: %s" % (labels[i], name, tips(v)))))
        out.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>' % (
            left + slot * i + slot / 2, h - 8, _e(labels[i])))
    if threshold_after is not None:
        x = left + slot * (threshold_after + 1)
        out.append('<line class="threshold" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (
            x, x, top, top + ph))
        out.append('<text x="%.1f" y="%d">20%%: the line this page draws</text>' % (x + 6, top + 10))
    out.append("</svg>")
    return "".join(out)


def _money_chart(snap, cur):
    rows = trends.money_by_month(snap)
    labels = [_month_label(m, i == 0) for i, (m, _c, _f) in enumerate(rows)]
    kept = [max(c - f, 0) for _m, c, f in rows]
    fees = [f for _m, _c, f in rows]
    svg = _stacked_chart(
        "Came in by month, split into kept and fees", labels,
        lambda v: money(v, cur),
        [("Kept", "--s1", kept), ("Fees", "--s2", fees)], scale=100)
    return (
        '<div class="card" id="chart-money"><div class="label">Came in, month by month</div>'
        '<p class="sub">Each column is what came in that month; the orange top is what fees '
        'took. Amounts in %s.</p>%s%s</div>'
    ) % (_e(cur), _legend([("Kept", "--s1", ""), ("Fees", "--s2", "")]), svg)


def _stopped_chart(snap, cur):
    rows = trends.stopped_by_month(snap)
    labels = [_month_label(m, i == 0) for i, (m, _v) in enumerate(rows)]
    series = [(CLASS_TITLES[c], CLASS_COLOURS[c], [v[c] for _m, v in rows])
              for c in classify.CLASSES]
    svg = _stacked_chart(
        "Monthly money that stopped, by month and cause", labels,
        lambda v: money(v, cur) + " per month", series, scale=100)
    return (
        '<div class="card" id="chart-stopped"><div class="label">Stopped, month by month</div>'
        '<p class="sub">The monthly amount of each recurring order, in the month it stopped, '
        'by cause. Amounts in %s per month.</p>%s%s</div>'
    ) % (_e(cur), _legend([(n, v, "") for n, v, _ in series]), svg)


def _bin_label(lo, hi):
    return "%d%%+" % lo if hi is None else "%d–%d%%" % (lo, hi)


def _fee_bins_chart(snap):
    bins = trends.fee_share_bins(snap)
    labels = [_bin_label(lo, hi) for lo, hi, _n in bins]
    upto = [n if hi is not None and hi <= 20 else 0 for lo, hi, n in bins]
    over = [n if hi is None or hi > 20 else 0 for lo, hi, n in bins]
    last_under = max(i for i, (lo, hi, _n) in enumerate(bins) if hi is not None and hi <= 20)
    svg = _stacked_chart(
        "Contributions by the share of them that fees took", labels,
        lambda v: "%s contributions" % _count(int(v)),
        [("Up to 20%", "--muted", upto), ("Over 20%", "--s2", over)],
        threshold_after=last_under)
    return (
        '<div class="card" id="chart-fee-bins"><div class="label">How much fees took from each '
        'contribution</div><p class="sub">Contributions counted by their fee share. Everything '
        'right of the line lost more than a fifth to fees.</p>%s%s</div>'
    ) % (_legend([("Up to 20%", "--muted", ""), ("Over 20%", "--s2", "")]), svg)


def _story(snap, cur):
    came = figures.came_in(snap).total_cents
    fee = figures.fees(snap).total_cents
    fl = leak.fee_leak(snap)
    sm = leak.stopped_monthly(snap)
    over_ids = {id(s.contribution) for s in fl.over}
    shares = leak.fee_shares(snap)
    over_amounts = [s.contribution["amount"]["valueInCents"] for s in shares
                    if id(s.contribution) in over_ids]
    rest_amounts = [s.contribution["amount"]["valueInCents"] for s in shares
                    if id(s.contribution) not in over_ids]

    def avg(xs):
        return sum(xs) // len(xs) if xs else 0

    failed = leak.recoverable_cents(sm)
    chose = sm.class_cents(classify.CANCELLED_BY_CHOICE)
    total = sm.total_cents()
    over_avg, rest_avg = avg(over_amounts), avg(rest_amounts)
    fee_title = ("Fees took the biggest share of the smaller contributions"
                 if over_amounts and rest_amounts and over_avg < rest_avg
                 else "Where fees took more than a fifth")
    cards = [
        ("--s2", "%s of what came in" % _share(fee, came), fee_title,
         "%s of %s contributions lost more than 20%% to fees. They averaged %s, against %s "
         "for the rest." % (_count(len(fl.over)), _count(fl.contributions),
                            money(over_avg, cur), money(rest_avg, cur)),
         "On Stripe: where the processor charges a fixed amount per charge, a minimum amount "
         "or a yearly plan means fewer charges carry that fixed part."),
        ("--s2", "%s per month" % grouped(failed, cur), "Not everyone who stopped chose to leave",
         "%s of the monthly money that stopped did so after a failed charge, not after a "
         "cancellation." % _share(failed, total),
         "On Stripe: retry failed charges on a schedule and ask for an updated card before "
         "the subscription is cancelled."),
        ("--s1", "%s per month" % grouped(chose, cur), "The part only the product wins back",
         "%s of the monthly money that stopped did so because the contributor cancelled."
         % _share(chose, total),
         "On Stripe: ask for the reason at cancellation, and offer a pause instead of an end."),
    ]
    html = "".join(
        '<div class="card" style="--c: var(%s)"><div class="big">%s</div><h3>%s</h3>'
        '<p>%s</p><p class="do">%s</p></div>' % (var, _e(big), _e(title), _e(fact), _e(do))
        for var, big, title, fact, do in cards)
    return '<div class="story" id="story">%s</div><!-- /story -->' % html


def _overview(snap, cur):
    came = figures.came_in(snap).total_cents
    fee = figures.fees(snap).total_cents
    sm = leak.stopped_monthly(snap)
    fl = leak.fee_leak(snap)
    tiles = "".join([
        _tile("Promised", grouped(figures.promised(snap).total_cents, cur)),
        _tile("Came in", grouped(came, cur)),
        _tile("Lost to fees", grouped(fee, cur), "%s of what came in" % _share(fee, came)),
        _tile("Stopped arriving", grouped(sm.total_cents(), cur) + " /mo"),
        _tile("From failed charges", grouped(leak.recoverable_cents(sm), cur) + " /mo",
              "may still be recoverable"),
        _tile("Over 20% lost to fees", "%s of %s" % (_count(len(fl.over)), _count(fl.contributions)),
              "contributions"),
    ])
    bars = [
        _bar("Where the money that came in went", [
            ("Kept", max(came - fee, 0), "--s1"),
            ("Fees", fee, "--s2"),
        ], cur),
        _bar("Why monthly money stopped arriving", [
            (CLASS_TITLES[cls], sm.class_cents(cls), CLASS_COLOURS[cls])
            for cls in classify.CLASSES
        ], cur),
    ]
    return '<ul class="tiles">%s</ul>\n<div class="grid">%s</div>' % (tiles, "".join(bars))


def _date(text):
    return datetime.strptime(text[:10], "%Y-%m-%d").strftime("%b %d, %Y").replace(" 0", " ")


def render(snap):
    figures.check_currencies(snap)
    h = snap["header"]
    cur = h["currency"]
    came = figures.came_in(snap)
    fee = figures.fees(snap)
    prom = figures.promised(snap)
    parts = [
        '<p id="headline"><strong>%s</strong></p>' % _e(headline(snap)),
        _overview(snap, cur),
        "<h2>Month by month</h2>",
        '<p class="lead">Hover a column for its exact amount.</p>',
        '<div class="grid">%s%s</div>' % (_money_chart(snap, cur), _stopped_chart(snap, cur)),
        "<h2>Fees, contribution by contribution</h2>",
        _fee_bins_chart(snap),
        "<h2>What a business on Stripe would do with this</h2>",
        '<p class="lead">The same three leaks show up in any business that bills through '
        "Stripe. Each card is this collective's number, then the usual fix.</p>",
        _story(snap, cur),
        "<h2>Where it slipped away</h2>",
        _fee_share_section(leak.fee_leak(snap), cur, snap),
        _stopped_monthly_section(leak.stopped_monthly(snap), cur, snap),
        "<h2>Every figure, with the movements behind it</h2>",
        _simple_figure("figure-came-in", "Came in", came, [_tx_row(t, cur) for t in came.rows]),
        _simple_figure("figure-fees", "Fees", fee, [_tx_row(f, cur) for f, _ in fee.rows]),
        _simple_figure("figure-promised", "Promised", prom, [
            "<li>%s · counted %s</li>" % (_order_text(o, cur), _e(money(c, cur)))
            for o, c in prom.rows
        ]),
        _stopped_figure(snap, cur),
        "<h2>Also in the data</h2>",
        "<h3>Refunds</h3>\n" + _ul([_tx_row(t, cur) for t in figures.refunds(snap)]),
        "<h3>Fees without a matching contribution</h3>\n"
        + _ul([_tx_row(t, cur) for t in figures.unmatched_fees(snap)]),
    ]
    if prom.rows_not_counted:
        parts.append("<h3>Orders not counted in promised</h3>\n" + _ul([
            "<li>%s · %s</li>" % (_order_text(o, cur), _e(why)) for o, why in prom.rows_not_counted
        ]))
    parts.append("<h3>Promised, defined</h3>\n<p>%s</p>" % _e(figures.PROMISED_DEFINITION))
    period = h["period"]
    bar = (
        '<header class="topbar"><div><span class="dot"></span>%s'
        '<span class="pill">%s · Open Collective</span></div></header>'
    ) % (_e(TITLE), _e(h["collective"]))
    head = (
        "<h1>Where %s's money went</h1>\n"
        '<p class="lead">%s to %s. Every number on this page opens the movements behind it.</p>\n'
        '<p class="meta">Source: Open Collective, snapshot fetched %s, period %s to %s, '
        "amounts in %s.</p>"
    ) % (_e(h["collective"]), _e(_date(period["from"])), _e(_date(period["to"])),
         _e(h["fetched_at"]), _e(period["from"]), _e(period["to"]), _e(cur))
    foot = (
        "<footer>Built from the public Open Collective API. No names of people are fetched "
        "or shown; rows carry only their ids.</footer>"
    )
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n%s\n<main>\n%s\n%s\n%s\n"
        "</main>\n</body>\n</html>\n"
    ) % (_e(TITLE), STYLE, bar, head, "\n".join(parts), foot)
