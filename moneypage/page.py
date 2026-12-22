"""Render the snapshot as one static HTML page: no script, no external asset."""

from html import escape

from moneypage import classify, figures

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


def _tx_row(t, currency):
    return "<li>%s · %s · %s · %s · %s</li>" % (
        _e(t["id"]), _e(t["kind"]), _e(t["type"]), _e(t["createdAt"]),
        _e(money(t["amount"]["valueInCents"], currency)),
    )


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


def render(snap):
    h = snap["header"]
    cur = h["currency"]
    came = figures.came_in(snap)
    fee = figures.fees(snap)
    prom = figures.promised(snap)
    parts = [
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
        "<h1>Money page</h1>\n"
        "<p>Source: Open Collective, snapshot fetched %s, period %s to %s, amounts in %s.</p>"
    ) % (_e(h["fetched_at"]), _e(period["from"]), _e(period["to"]), _e(cur))
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        "<title>Money page</title>\n</head>\n<body>\n%s\n%s\n</body>\n</html>\n"
    ) % (head, "\n".join(parts))
