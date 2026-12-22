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


def render(snap):
    figures.check_currencies(snap)
    h = snap["header"]
    cur = h["currency"]
    came = figures.came_in(snap)
    fee = figures.fees(snap)
    prom = figures.promised(snap)
    parts = [
        '<p id="headline"><strong>%s</strong></p>' % _e(headline(snap)),
        _fee_share_section(leak.fee_leak(snap), cur, snap),
        _stopped_monthly_section(leak.stopped_monthly(snap), cur, snap),
        _simple_figure("figure-came-in", "Came in", came, [_tx_row(t, cur) for t in came.rows]),
        _simple_figure("figure-fees", "Fees", fee, [_tx_row(f, cur) for f, _ in fee.rows]),
        _simple_figure("figure-promised", "Promised", prom, [
            "<li>%s · counted %s</li>" % (_order_text(o, cur), _e(money(c, cur)))
            for o, c in prom.rows
        ]),
        _stopped_figure(snap, cur),
        "<h2>Refunds</h2>\n" + _ul([_tx_row(t, cur) for t in figures.refunds(snap)]),
        "<h2>Fees without a matching contribution</h2>\n"
        + _ul([_tx_row(t, cur) for t in figures.unmatched_fees(snap)]),
    ]
    if prom.rows_not_counted:
        parts.append("<h2>Orders not counted in promised</h2>\n" + _ul([
            "<li>%s · %s</li>" % (_order_text(o, cur), _e(why)) for o, why in prom.rows_not_counted
        ]))
    parts.append("<h2>Promised, defined</h2>\n<p>%s</p>" % _e(figures.PROMISED_DEFINITION))
    period = h["period"]
    head = (
        "<h1>" + _e(TITLE) + "</h1>\n"
        "<p>Source: Open Collective, snapshot fetched %s, period %s to %s, amounts in %s.</p>"
    ) % (_e(h["fetched_at"]), _e(period["from"]), _e(period["to"]), _e(cur))
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        "<title>%s</title>\n</head>\n<body>\n%s\n%s\n</body>\n</html>\n"
    ) % (_e(TITLE), head, "\n".join(parts))
