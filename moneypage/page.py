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
    return "%s%s.%02d %s" % (sign, format(cents // 100, ","), cents % 100, currency)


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
    return '<ul class="rows">\n%s\n</ul>' % "\n".join(items)


def _simple_figure(did, title, fig, rows_html):
    summary = "%s: %s (%s rows)" % (_e(title), _e(money(fig.total_cents, fig.currency)), _count(len(fig.rows)))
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
                              "%s: %s" % (_e(CLASS_TITLES[cls]), _count(len(groups[cls]))), _ul(items)))
    url = "https://opencollective.com/%s/manage/orders" % snap["header"]["collective"]
    body = "<p>%s</p>\n<p>%s</p>\n%s" % (_e(STOPPED_DEFINITION), _link(url), "\n".join(inner))
    return _details("figure-stopped", "Stopped recurring: %s" % _count(total), body)


def _percent(share):
    return "%.1f%%" % (float(share) * 100)


def _fee_share_section(fl, cur, snap):
    items = [
        "<li>%s · fees %s · share %s</li>" % (
            _tx_text(s.contribution, cur), _e(money(s.fee_cents, cur)), _e(_percent(s.share)))
        for s in fl.over
    ]
    summary = "Lost more than 20%% to fees: %s of %s contributions, %s in fees" % (
        _count(len(fl.over)), _count(fl.contributions), _e(money(fl.fees_cents, cur)))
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
  --paper: #fbfaf7; --ink: #1b1b19; --ink-2: #6b6a65; --rule: #e4e1d9; --wash: #f3f1ec;
  --leak: #d9442b; --kept: #cdcac2; --chose: #3d3c38; --paused: #9d9a92; --unknown: #c9b98f;
  --serif: "Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --paper: #131312; --ink: #ecebe7; --ink-2: #9a988f; --rule: #2b2a27; --wash: #1b1a18;
    --leak: #f0603f; --kept: #4b4943; --chose: #d6d4cc; --paused: #807d75; --unknown: #6e6448;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 16px/1.6 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  -webkit-font-smoothing: antialiased; }
main { max-width: 54rem; margin: 0 auto; padding: 4rem 1.5rem 5rem; }
.kicker { font-size: .78rem; letter-spacing: .08em; text-transform: uppercase;
  color: var(--ink-2); margin: 0 0 1rem; }
h1 { font-family: var(--serif); font-weight: 600; font-size: 3.1rem; line-height: 1.08;
  letter-spacing: -.015em; margin: 0 0 1.5rem; }
#headline { font-family: var(--serif); font-size: 1.4rem; line-height: 1.5; margin: 0 0 2.5rem;
  max-width: 44rem; }
#headline strong { font-weight: 400; }
.num { font-variant-numeric: tabular-nums; }
.tiles { display: grid; grid-template-columns: repeat(3, 1fr); margin: 0 0 1rem; padding: 0;
  list-style: none; border-top: 2px solid var(--ink); }
.tile { padding: .9rem 1rem .9rem 0; border-bottom: 1px solid var(--rule); }
.tile + .tile { padding-left: 1rem; }
.tile:nth-child(3n+1) { padding-left: 0; }
.tile:nth-child(3n+2), .tile:nth-child(3n+3) { border-left: 1px solid var(--rule); }
.tile .label { font-size: .72rem; letter-spacing: .07em; text-transform: uppercase;
  color: var(--ink-2); }
.tile .value { font-size: 1.55rem; font-weight: 600; font-variant-numeric: tabular-nums;
  margin-top: .15rem; }
.tile .note { color: var(--ink-2); font-size: .8rem; }
.tile.leak .value { color: var(--leak); }
.meta { color: var(--ink-2); font-size: .78rem; margin: .5rem 0 0; }
.chapter { margin-top: 5rem; }
.chapter .no { font-size: .78rem; letter-spacing: .08em; text-transform: uppercase;
  color: var(--leak); font-weight: 600; border-top: 2px solid var(--ink); padding-top: .8rem; }
.chapter.calm .no { color: var(--ink-2); }
.chapter h2 { font-family: var(--serif); font-weight: 600; font-size: 2rem; line-height: 1.15;
  letter-spacing: -.01em; margin: .6rem 0 1rem; }
.big { font-size: 3.4rem; font-weight: 650; line-height: 1; letter-spacing: -.02em;
  color: var(--leak); margin: 0 0 1rem; font-variant-numeric: tabular-nums; }
.chapter.calm .big { color: var(--ink); }
.fact { font-family: var(--serif); font-size: 1.2rem; line-height: 1.5; max-width: 40rem;
  margin: 0 0 .9rem; }
.fix { color: var(--ink-2); max-width: 40rem; margin: 0 0 2rem; padding-left: .9rem;
  border-left: 2px solid var(--rule); }
.fix b { color: var(--ink); font-weight: 600; }
.figure { margin: 0 0 2.5rem; }
.figure .label { font-weight: 600; margin: 0 0 .15rem; }
.figure .sub { color: var(--ink-2); font-size: .85rem; margin: 0 0 .9rem; }
.figure svg { display: block; width: 100%; height: auto; }
svg text { fill: var(--ink-2); font: 12px system-ui, sans-serif; }
svg text.v { fill: var(--ink); font-weight: 600; }
svg text.lk { fill: var(--leak); font-weight: 600; }
svg .gridline { stroke: var(--rule); stroke-width: 1; }
svg .base { stroke: var(--ink); stroke-width: 1; }
svg .threshold { stroke: var(--ink); stroke-width: 1; stroke-dasharray: 3 3; }
.bar { display: flex; gap: 2px; height: 18px; margin: .3rem 0 .6rem; }
.bar span { display: block; border-radius: 2px; min-width: 0; }
.legend { display: flex; flex-wrap: wrap; gap: .25rem 1.25rem; margin: 0 0 .9rem; padding: 0;
  list-style: none; font-size: .85rem; }
.legend li::before { content: ""; display: inline-block; width: .65rem; height: .65rem;
  border-radius: 2px; margin-right: .4rem; vertical-align: -.03rem; background: var(--c); }
.legend .amount { color: var(--ink-2); font-variant-numeric: tabular-nums; }
.ledger { margin-top: 5rem; }
.ledger > h2 { font-family: var(--serif); font-weight: 600; font-size: 1.5rem; margin: 0 0 .3rem;
  border-top: 2px solid var(--ink); padding-top: .8rem; }
.ledger > p { color: var(--ink-2); margin: 0 0 1.5rem; }
.ledger h3 { font-size: .78rem; letter-spacing: .08em; text-transform: uppercase;
  color: var(--ink-2); margin: 2rem 0 .5rem; }
details { border-top: 1px solid var(--rule); }
details:last-of-type { border-bottom: 1px solid var(--rule); }
details details { border: 0; margin-left: 1.4rem; }
summary { cursor: pointer; padding: .7rem 0; font-weight: 500; list-style: none;
  font-variant-numeric: tabular-nums; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "+"; display: inline-block; width: 1.4rem; color: var(--ink-2); }
details[open] > summary::before { content: "\\2212"; }
details > :not(summary) { margin-left: 1.4rem; }
details > :last-child { margin-bottom: 1rem; }
details p { color: var(--ink-2); font-size: .88rem; max-width: 44rem; }
a { color: inherit; text-decoration-color: var(--ink-2); text-underline-offset: 2px; }
.rows { list-style: none; margin: 0; padding: 0; max-height: 22rem; overflow: auto;
  border: 1px solid var(--rule); background: var(--wash);
  font: 12px/1.65 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.rows li { padding: .1rem .6rem; overflow-wrap: anywhere; }
.rows li:nth-child(even) { background: var(--paper); }
footer { color: var(--ink-2); font-size: .8rem; margin-top: 4rem; padding-top: 1rem;
  border-top: 1px solid var(--rule); }
@media (max-width: 40rem) {
  h1 { font-size: 2.2rem; } .big { font-size: 2.5rem; } .tiles { grid-template-columns: 1fr 1fr; }
  .tile:nth-child(n) { padding-left: 0; border-left: 0; }
}
"""

CLASS_COLOURS = {
    classify.CHARGE_FAILED: "--leak",
    classify.CANCELLED_BY_CHOICE: "--chose",
    classify.PAUSED: "--paused",
    classify.UNKNOWN: "--unknown",
}


def _count(n):
    return format(n, ",")


def _tile(label, value, note="", leak_=False):
    note_html = '<div class="note">%s</div>' % _e(note) if note else ""
    return '<li class="tile%s"><div class="label">%s</div><div class="value">%s</div>%s</li>' % (
        " leak" if leak_ else "", _e(label), _e(value), note_html)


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
        '<div class="figure"><div class="label">%s</div>'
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


def _stacked_chart(aria, labels, tips, series, scale=1, threshold_after=None,
                   top_labels=None, sublabels=None, axis=True):
    """An SVG column chart drawn at its own width (860), so text stays 12px.

    series: (name, colour variable, values), one column per label, stacked from the base.
    top_labels: text over each column (or None); sublabels: a second line under each label.
    Each segment carries a <title> for hover.
    """
    w = 860
    left = 44 if axis else 4
    top = 26 if top_labels else 10
    if threshold_after is not None:
        top += 22
    bottom = 44 if sublabels else 26
    ph = 220
    h = top + ph + bottom
    pw = w - left - 4
    n = len(labels)
    totals = [sum(s[2][i] for s in series) for i in range(n)]
    ticks = _ticks(max(totals) / scale if totals else 0)
    ymax = ticks[-1] * scale
    slot = pw / n if n else pw
    bw = min(slot * 0.62, 70)
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="%s">' % (w, h, _e(aria))]
    if axis:
        for v in ticks[1:]:
            y = top + ph - (v * scale / ymax) * ph
            out.append('<line class="gridline" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (
                left, w - 4, y, y))
            out.append('<text x="%d" y="%.1f" text-anchor="end">%s</text>' % (
                left - 8, y + 4, _e(_compact(v))))
    out.append('<line class="base" x1="%d" x2="%d" y1="%d" y2="%d"/>' % (
        left, w - 4, top + ph, top + ph))
    for i in range(n):
        x = left + slot * i + (slot - bw) / 2
        cx = left + slot * i + slot / 2
        base = top + ph
        for name, var, values in series:
            v = values[i]
            if v <= 0:
                continue
            hgt = v / ymax * ph
            base -= hgt
            out.append(
                '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1.5" '
                'style="fill: var(%s)"><title>%s</title></rect>' % (
                    x, base, bw, hgt, var, _e("%s · %s: %s" % (labels[i], name, tips(v)))))
        if top_labels and top_labels[i]:
            text, cls = top_labels[i]
            out.append('<text class="%s" x="%.1f" y="%.1f" text-anchor="middle">%s</text>' % (
                cls, cx, base - 6, _e(text)))
        out.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>' % (
            cx, top + ph + 18, _e(labels[i])))
        if sublabels and sublabels[i]:
            out.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>' % (
                cx, top + ph + 35, _e(sublabels[i])))
    if threshold_after is not None:
        x = left + slot * (threshold_after + 1)
        out.append('<line class="threshold" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (
            x, x, 2, top + ph))
        out.append('<text class="lk" x="%.1f" y="12">more than 20%% lost to fees \u2192</text>'
                   % (x + 8))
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
        [("Kept", "--kept", kept), ("Fees", "--leak", fees)], scale=100)
    return (
        '<div class="figure" id="chart-money"><div class="label">Came in, month by month</div>'
        '<p class="sub">The red top of each column is what fees took that month. In %s; '
        'hover a column for the exact amount.</p>%s%s</div>'
    ) % (_e(cur), _legend([("Kept", "--kept", ""), ("Fees", "--leak", "")]), svg)


def _stopped_chart(snap, cur):
    rows = trends.stopped_by_month(snap)
    labels = [_month_label(m, i == 0) for i, (m, _v) in enumerate(rows)]
    series = [(CLASS_TITLES[c], CLASS_COLOURS[c], [v[c] for _m, v in rows])
              for c in classify.CLASSES]
    svg = _stacked_chart(
        "Monthly money that stopped, by month and cause", labels,
        lambda v: money(v, cur) + " per month", series, scale=100)
    return (
        '<div class="figure" id="chart-stopped"><div class="label">Stopped, month by month'
        '</div><p class="sub">Each recurring order at its monthly amount, in the month it '
        'stopped, by cause. In %s per month.</p>%s%s</div>'
    ) % (_e(cur), _legend([(n, v, "") for n, v, _ in series]), svg)


def _bin_label(lo, hi):
    return "%d%%+" % lo if hi is None else "%d–%d%%" % (lo, hi)


def _fee_bins_chart(snap, cur):
    bins = trends.fee_share_bins(snap)
    avgs = trends.fee_share_bin_averages(snap)
    labels = [_bin_label(lo, hi) for lo, hi, _n in bins]
    is_over = [hi is None or hi > 20 for lo, hi, _n in bins]
    upto = [0 if o else n for o, (_lo, _hi, n) in zip(is_over, bins)]
    over = [n if o else 0 for o, (_lo, _hi, n) in zip(is_over, bins)]
    tops = [(_count(n), "lk" if o else "v") if n else None
            for o, (_lo, _hi, n) in zip(is_over, bins)]
    subs = ["avg %s" % money(a, cur) if a is not None else "" for a in avgs]
    last_under = max(i for i, o in enumerate(is_over) if not o)
    svg = _stacked_chart(
        "Contributions by the share of them that fees took", labels,
        lambda v: "%s contributions" % _count(int(v)),
        [("Up to 20%", "--kept", upto), ("Over 20%", "--leak", over)],
        threshold_after=last_under, top_labels=tops, sublabels=subs, axis=False)
    return (
        '<div class="figure" id="chart-fee-bins"><div class="label">Contributions by the share '
        'fees took from them</div><p class="sub">The number over each column counts the '
        'contributions; the line under it is their average amount.</p>%s</div>'
    ) % svg


def _stories(snap, cur):
    """The three chapters' words: (id, number, big, title, fact, fix)."""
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

    over_avg, rest_avg = avg(over_amounts), avg(rest_amounts)
    fee_title = ("Fees took the biggest share of the smallest contributions"
                 if over_amounts and rest_amounts and over_avg < rest_avg
                 else "Where fees took more than a fifth")
    failed = leak.recoverable_cents(sm)
    chose = sm.class_cents(classify.CANCELLED_BY_CHOICE)
    total = sm.total_cents()
    return [
        ("story-fees", "01 · Fees", "%s vs %s" % (money(over_avg, cur), money(rest_avg, cur)),
         fee_title,
         "Of %s contributions, %s lost more than 20%% to fees. They averaged %s, against %s "
         "for the rest. Across everything that came in, fees took %s."
         % (_count(fl.contributions), _count(len(fl.over)), money(over_avg, cur),
            money(rest_avg, cur), _share(fee, came)),
         "Where the processor charges a fixed amount per charge, a minimum amount or a yearly "
         "plan means fewer charges carry that fixed part."),
        ("story-failed", "02 · Failed charges", "%s per month" % grouped(failed, cur),
         "Not everyone who stopped chose to leave",
         "%s of the monthly money that stopped did so after a failed charge, not after a "
         "cancellation." % _share(failed, total),
         "Retry failed charges on a schedule, and ask for an updated card before the "
         "subscription is cancelled."),
        ("story-cancelled", "03 · Cancellations", "%s per month" % grouped(chose, cur),
         "The part only the product wins back",
         "%s of the monthly money that stopped did so because the contributor cancelled."
         % _share(chose, total),
         "Ask for the reason at cancellation, and offer a pause instead of an end."),
    ]


def _chapter(story, body, calm=False):
    sid, no, big, title, fact, fix = story
    return (
        '<section class="chapter%s" id="%s"><div class="no">%s</div><h2>%s</h2>'
        '<p class="big">%s</p><p class="fact">%s</p>'
        '<p class="fix"><b>On Stripe:</b> %s</p>%s</section>'
    ) % (" calm" if calm else "", sid, _e(no), _e(title), _e(big), _e(fact), _e(fix), body)


def _overview(snap, cur):
    came = figures.came_in(snap).total_cents
    fee = figures.fees(snap).total_cents
    sm = leak.stopped_monthly(snap)
    fl = leak.fee_leak(snap)
    tiles = "".join([
        _tile("Promised", grouped(figures.promised(snap).total_cents, cur)),
        _tile("Came in", grouped(came, cur)),
        _tile("Lost to fees", grouped(fee, cur), "%s of what came in" % _share(fee, came),
              leak_=True),
        _tile("Stopped arriving", grouped(sm.total_cents(), cur) + " /mo"),
        _tile("From failed charges", grouped(leak.recoverable_cents(sm), cur) + " /mo",
              "may still be recoverable", leak_=True),
        _tile("Over 20% lost to fees", "%s of %s" % (_count(len(fl.over)), _count(fl.contributions)),
              "contributions", leak_=True),
    ])
    return '<ul class="tiles">%s</ul>' % tiles


def _date(text):
    return datetime.strptime(text[:10], "%Y-%m-%d").strftime("%b %d, %Y").replace(" 0", " ")


def render(snap):
    figures.check_currencies(snap)
    h = snap["header"]
    cur = h["currency"]
    came = figures.came_in(snap)
    fee = figures.fees(snap)
    prom = figures.promised(snap)
    sm = leak.stopped_monthly(snap)
    fees_story, failed_story, cancelled_story = _stories(snap, cur)
    period = h["period"]
    parts = [
        '<p class="kicker">%s · Open Collective · %s to %s</p>' % (
            _e(h["collective"]), _e(_date(period["from"])), _e(_date(period["to"]))),
        "<h1>Where %s's money went</h1>" % _e(h["collective"]),
        '<p id="headline"><strong>%s</strong></p>' % _e(headline(snap)),
        _overview(snap, cur),
        '<p class="meta">Source: Open Collective, snapshot fetched %s, period %s to %s, '
        "amounts in %s. Every number opens the movements behind it in the ledger below.</p>"
        % (_e(h["fetched_at"]), _e(period["from"]), _e(period["to"]), _e(cur)),
        _chapter(fees_story, _fee_bins_chart(snap, cur) + _bar(
            "Where the money that came in went", [
                ("Kept", max(came.total_cents - fee.total_cents, 0), "--kept"),
                ("Fees", fee.total_cents, "--leak"),
            ], cur) + _money_chart(snap, cur)),
        _chapter(failed_story, _bar("Why monthly money stopped arriving", [
            (CLASS_TITLES[cls], sm.class_cents(cls), CLASS_COLOURS[cls])
            for cls in classify.CLASSES
        ], cur) + _stopped_chart(snap, cur)),
        _chapter(cancelled_story, "", calm=True),
        '<section class="ledger"><h2>The ledger</h2>'
        "<p>Every figure above, with the movements that make it up.</p>",
        "<h3>Where it slipped away</h3>",
        _fee_share_section(leak.fee_leak(snap), cur, snap),
        _stopped_monthly_section(sm, cur, snap),
        "<h3>Every figure</h3>",
        _simple_figure("figure-came-in", "Came in", came, [_tx_row(t, cur) for t in came.rows]),
        _simple_figure("figure-fees", "Fees", fee, [_tx_row(f, cur) for f, _ in fee.rows]),
        _simple_figure("figure-promised", "Promised", prom, [
            "<li>%s · counted %s</li>" % (_order_text(o, cur), _e(money(c, cur)))
            for o, c in prom.rows
        ]),
        _stopped_figure(snap, cur),
        "<h3>Refunds</h3>\n" + _ul([_tx_row(t, cur) for t in figures.refunds(snap)]),
        "<h3>Fees without a matching contribution</h3>\n"
        + _ul([_tx_row(t, cur) for t in figures.unmatched_fees(snap)]),
    ]
    if prom.rows_not_counted:
        parts.append("<h3>Orders not counted in promised</h3>\n" + _ul([
            "<li>%s · %s</li>" % (_order_text(o, cur), _e(why)) for o, why in prom.rows_not_counted
        ]))
    parts.append("<h3>Promised, defined</h3>\n<p>%s</p></section>" % _e(figures.PROMISED_DEFINITION))
    foot = (
        "<footer>Built from the public Open Collective API. No names of people are fetched "
        "or shown; rows carry only their ids.</footer>"
    )
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n<main>\n%s\n%s\n"
        "</main>\n</body>\n</html>\n"
    ) % (_e(TITLE), STYLE, "\n".join(parts), foot)
