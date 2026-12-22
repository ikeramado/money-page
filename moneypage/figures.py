"""Three figures over a snapshot: came in, fees and promised. Pure functions."""

from dataclasses import dataclass, field
from datetime import datetime

FEE_KINDS = ("PAYMENT_PROCESSOR_FEE", "HOST_FEE")
MULTIPLIERS = {"MONTHLY": 12, "QUARTERLY": 4, "YEARLY": 1}

PROMISED_DEFINITION = (
    "Promised is every active recurring order counted over the 365-day period "
    "(monthly 12 times, quarterly 4 times, yearly once) plus every one-time order "
    "created in the period, whatever its status, each counted once at its amount."
)


@dataclass
class Figure:
    total_cents: int
    currency: str
    rows: list
    source_url: str
    definition: str
    rows_not_counted: list = field(default_factory=list)


def _time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _check_currency(snap, row_id, amount):
    if amount["currency"] != snap["header"]["currency"]:
        raise ValueError(
            "row %s is in %s, the header says %s"
            % (row_id, amount["currency"], snap["header"]["currency"])
        )


def check_currencies(snap):
    """Refuse a snapshot holding any transaction or order in another currency.

    The page labels every amount with the header's currency, so one row in
    another currency would be shown with the wrong unit. Nothing is converted.
    """
    for row in snap["transactions"] + snap["orders"]:
        _check_currency(snap, row["id"], row["amount"])


def _transactions_url(snap):
    return "https://opencollective.com/%s/transactions" % snap["header"]["collective"]


def _contributions(snap):
    return [
        t for t in snap["transactions"]
        if t["type"] == "CREDIT" and t["kind"] == "CONTRIBUTION" and not t["isRefund"]
    ]


def _fee_transactions(snap):
    return [
        t for t in snap["transactions"]
        if t["type"] == "DEBIT" and t["kind"] in FEE_KINDS
    ]


def came_in(snap):
    rows = _contributions(snap)
    for t in rows:
        _check_currency(snap, t["id"], t["amount"])
    return Figure(
        total_cents=sum(t["amount"]["valueInCents"] for t in rows),
        currency=snap["header"]["currency"],
        rows=rows,
        source_url=_transactions_url(snap),
        definition="Contributions received in the period, refunds not subtracted.",
    )


def fees(snap):
    by_group = {}
    for c in _contributions(snap):
        by_group.setdefault(c["group"], c)
    rows = []
    for t in _fee_transactions(snap):
        c = by_group.get(t["group"])
        if c is not None:
            _check_currency(snap, t["id"], t["amount"])
            rows.append((t, c))
    return Figure(
        total_cents=sum(abs(f["amount"]["valueInCents"]) for f, _ in rows),
        currency=snap["header"]["currency"],
        rows=rows,
        source_url=_transactions_url(snap),
        definition="Processor and host fees of the same group as a contribution.",
    )


def unmatched_fees(snap):
    groups = {c["group"] for c in _contributions(snap)}
    return [t for t in _fee_transactions(snap) if t["group"] not in groups]


def refunds(snap):
    # REFUND is not a TransactionKind in the API: refunds come from isRefund.
    return [t for t in snap["transactions"] if t["isRefund"]]


def promised(snap):
    start = _time(snap["header"]["period"]["from"])
    end = _time(snap["header"]["period"]["to"])
    rows = []
    not_counted = []
    for o in snap["orders"]:
        freq = o["frequency"]
        if freq == "ONETIME":
            if start <= _time(o["createdAt"]) < end:
                counted = o["amount"]["valueInCents"]
            else:
                continue
        elif o["status"] != "ACTIVE":
            continue
        elif freq in MULTIPLIERS:
            counted = o["amount"]["valueInCents"] * MULTIPLIERS[freq]
        else:
            not_counted.append((o, "unknown frequency %s" % freq))
            continue
        _check_currency(snap, o["id"], o["amount"])
        rows.append((o, counted))
    return Figure(
        total_cents=sum(c for _, c in rows),
        currency=snap["header"]["currency"],
        rows=rows,
        source_url="https://opencollective.com/%s" % snap["header"]["collective"],
        definition=PROMISED_DEFINITION,
        rows_not_counted=not_counted,
    )
