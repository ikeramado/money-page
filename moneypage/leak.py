"""Where the money slips away: fee share per contribution, stopped and recoverable per month.

The rules are the decision page's ("Where the money slips away"). Pure functions.
"""

from dataclasses import dataclass, field
from datetime import datetime
from fractions import Fraction

from moneypage import classify, figures

FEE_SHARE_THRESHOLD = Fraction(1, 5)  # 20%: a contribution counts when its share is above it
MONTHLY_DIVISORS = {"MONTHLY": 1, "QUARTERLY": 3, "YEARLY": 12}

FEE_SHARE_DEFINITION = (
    "A contribution's fee share is the sum of the processor and host fees of its group, "
    "divided by its amount. Counted here: contributions whose share is above 20%."
)
STOPPED_MONTHLY_DEFINITION = (
    "Each recurring order that stopped in the period counts at its monthly amount "
    "(monthly as is, quarterly divided by 3, yearly divided by 12, rounded down to the cent). "
    "An order with no recorded activity is listed but not counted: its stop date is unknown."
)


@dataclass
class FeeShare:
    contribution: dict
    fee_cents: int
    share: Fraction


@dataclass
class FeeLeak:
    contributions: int  # contributions with a positive amount, all of them
    over: list  # FeeShare rows above the threshold
    fees_cents: int  # fees paid by the contributions in `over`


@dataclass
class StoppedMonthly:
    by_class: dict  # class -> list of (order, monthly_cents)
    not_counted: list = field(default_factory=list)  # (order, reason)

    def total_cents(self):
        return sum(c for rows in self.by_class.values() for _, c in rows)

    def class_cents(self, cls):
        return sum(c for _, c in self.by_class[cls])


def _time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def fee_shares(snap):
    """One FeeShare per contribution with a positive amount, in snapshot order."""
    fee_by_group = {}
    for fee, contribution in figures.fees(snap).rows:
        g = contribution["group"]
        fee_by_group[g] = fee_by_group.get(g, 0) + abs(fee["amount"]["valueInCents"])
    rows = []
    for c in figures.came_in(snap).rows:
        amount = c["amount"]["valueInCents"]
        if amount <= 0:
            continue
        fee = fee_by_group.get(c["group"], 0)
        rows.append(FeeShare(c, fee, Fraction(fee, amount)))
    return rows


def fee_leak(snap):
    shares = fee_shares(snap)
    over = [s for s in shares if s.share > FEE_SHARE_THRESHOLD]
    return FeeLeak(
        contributions=len(shares),
        over=over,
        fees_cents=sum(s.fee_cents for s in over),
    )


def _last_activity_time(order):
    acts = classify._ordered(order.get("activities"))
    if not acts or not acts[-1].get("createdAt"):
        return None
    return _time(acts[-1]["createdAt"])


def stopped_monthly(snap):
    start = _time(snap["header"]["period"]["from"])
    end = _time(snap["header"]["period"]["to"])
    result = StoppedMonthly(by_class={c: [] for c in classify.CLASSES})
    for cls, rows in classify.stopped(snap).items():
        for order, _used in rows:
            stopped_at = _last_activity_time(order)
            if stopped_at is None:
                result.not_counted.append((order, "no recorded activity, stop date unknown"))
                continue
            if not start <= stopped_at < end:
                continue
            divisor = MONTHLY_DIVISORS.get(order["frequency"])
            if divisor is None:
                result.not_counted.append((order, "unknown frequency %s" % order["frequency"]))
                continue
            figures._check_currency(snap, order["id"], order["amount"])
            result.by_class[cls].append((order, order["amount"]["valueInCents"] // divisor))
    return result


def recoverable_cents(monthly):
    """The charge-failed part of what stopped: money that failed, not money that left."""
    return monthly.class_cents(classify.CHARGE_FAILED)
