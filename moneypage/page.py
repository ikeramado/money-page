"""Render the snapshot as one static HTML page: no script, no external asset."""

from html import escape

from moneypage import classify, figures, leak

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
  --surface: #ffffff; --surface-2: #f6f6f4; --line: #e4e4e0;
  --text: #191919; --text-2: #666666;
  --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600;
  --accent: #257de0;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --surface: #191919; --surface-2: #222220; --line: #333331;
    --text: #efefef; --text-2: #9c9c9c;
    --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05;
    --accent: #338ced;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--surface); color: var(--text);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
main { max-width: 64rem; margin: 0 auto; padding: 3rem 1.25rem 4rem; }
h1 { font-size: 2.25rem; line-height: 1.15; margin: 0 0 .5rem; letter-spacing: -.01em; }
h2 { font-size: 1.15rem; margin: 2.75rem 0 .75rem; }
.meta { color: var(--text-2); font-size: .9rem; margin: 0 0 1.75rem; }
#headline { font-size: 1.2rem; line-height: 1.5; max-width: 46rem; margin: 0 0 2rem; }
#headline strong { font-weight: 500; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
  gap: .75rem; margin: 0 0 2rem; padding: 0; list-style: none; }
.tile { background: var(--surface-2); border: 1px solid var(--line); border-radius: 12px;
  padding: 1rem 1.1rem; }
.tile .label { color: var(--text-2); font-size: .85rem; }
.tile .value { font-size: 1.5rem; font-weight: 600; font-variant-numeric: tabular-nums;
  margin-top: .15rem; }
.tile .note { color: var(--text-2); font-size: .8rem; margin-top: .25rem; }
.figure { margin: 0 0 1.75rem; }
.figure .label { font-weight: 600; margin-bottom: .5rem; }
.bar { display: flex; gap: 2px; height: 28px; margin: 0 0 .5rem; }
.bar span { display: block; border-radius: 4px; min-width: 0; }
.legend { display: flex; flex-wrap: wrap; gap: .35rem 1.25rem; margin: 0; padding: 0;
  list-style: none; font-size: .9rem; }
.legend li::before { content: ""; display: inline-block; width: .7rem; height: .7rem;
  border-radius: 3px; margin-right: .4rem; vertical-align: -.05rem; background: var(--c); }
.legend .amount { color: var(--text-2); font-variant-numeric: tabular-nums; }
details { border: 1px solid var(--line); border-radius: 12px; margin: 0 0 .75rem;
  background: var(--surface); }
details details { border-radius: 8px; margin: .5rem 0; }
summary { cursor: pointer; padding: .85rem 1.1rem; font-weight: 600; list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "\25B8"; display: inline-block; width: 1.1rem; color: var(--text-2);
  transition: transform .15s; }
details[open] > summary::before { transform: rotate(90deg); }
details > :not(summary) { margin-left: 1.1rem; margin-right: 1.1rem; }
details > :last-child { margin-bottom: 1rem; }
details p { color: var(--text-2); font-size: .92rem; max-width: 48rem; }
a { color: var(--accent); }
ul { margin: 0; padding: 0; }
details ul, main > ul { list-style: none; max-height: 24rem; overflow: auto;
  border: 1px solid var(--line); border-radius: 8px;
  font: 12.5px/1.6 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
details li, main > ul li { padding: .2rem .65rem; border-bottom: 1px solid var(--line);
  overflow-wrap: anywhere; }
details li:nth-child(even), main > ul li:nth-child(even) { background: var(--surface-2); }
h3 { font-size: 1rem; margin: 1rem 0 .5rem; }
footer { color: var(--text-2); font-size: .85rem; margin-top: 3rem; padding-top: 1rem;
  border-top: 1px solid var(--line); }
"""


def _tile(label, value, note=""):
    note_html = '<div class="note">%s</div>' % _e(note) if note else ""
    return '<li class="tile"><div class="label">%s</div><div class="value">%s</div>%s</li>' % (
        _e(label), _e(value), note_html)


def _share(part, whole):
    return "%.1f%%" % (100.0 * part / whole) if whole else "0.0%"


def _bar(label, parts, cur):
    """A segmented bar of one whole: parts are (name, cents, colour variable)."""
    parts = [(n, c, v) for n, c, v in parts if c > 0]
    whole = sum(c for _, c, _ in parts)
    blocks, legend = [], []
    for name, cents, var in parts:
        tip = "%s: %s (%s)" % (name, money(cents, cur), _share(cents, whole))
        blocks.append('<span style="flex: %d 1 0; background: var(%s)" title="%s"></span>' % (
            cents, var, _e(tip)))
        legend.append('<li style="--c: var(%s)">%s <span class="amount">%s · %s</span></li>' % (
            var, _e(name), _e(grouped(cents, cur)), _e(_share(cents, whole))))
    return (
        '<div class="figure"><div class="label">%s</div>'
        '<div class="bar" role="img" aria-label="%s">%s</div>'
        '<ul class="legend">%s</ul></div>'
    ) % (_e(label), _e(label), "".join(blocks), "".join(legend))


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
        _tile("Over 20% lost to fees", "%d of %d" % (len(fl.over), fl.contributions),
              "contributions"),
    ])
    bars = [
        _bar("Where the money that came in went", [
            ("Kept", max(came - fee, 0), "--s1"),
            ("Fees", fee, "--s2"),
        ], cur),
        _bar("Why monthly money stopped arriving", [
            (CLASS_TITLES[cls], sm.class_cents(cls), var)
            for cls, var in zip(classify.CLASSES, ("--s2", "--s1", "--s3", "--s4"))
        ], cur),
    ]
    return '<ul class="tiles">%s</ul>\n%s' % (tiles, "\n".join(bars))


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
    head = (
        "<h1>" + _e(TITLE) + "</h1>\n"
        '<p class="meta">Source: Open Collective, snapshot fetched %s, period %s to %s, '
        "amounts in %s.</p>"
    ) % (_e(h["fetched_at"]), _e(period["from"]), _e(period["to"]), _e(cur))
    foot = (
        "<footer>Built from the public Open Collective API. No names of people are fetched "
        "or shown; rows carry only their ids.</footer>"
    )
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n<main>\n%s\n%s\n%s\n"
        "</main>\n</body>\n</html>\n"
    ) % (_e(TITLE), STYLE, head, "\n".join(parts), foot)
