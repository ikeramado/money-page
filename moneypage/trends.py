"""The page's charts as data: money by month, stopped money by month, fee shares by bin.

Pure functions over the snapshot. Every series restates rows the page already lists.
"""

from fractions import Fraction

from moneypage import classify, figures, leak

# Fee-share bins in percent, each holding shares above its low end and up to its high end
# (the first also holds 0%). Bins above 20 hold exactly the contributions the fee leak counts.
FEE_BINS = [(0, 5), (5, 10), (10, 15), (15, 20), (20, 30), (30, 50), (50, None)]


def months(snap):
    """Every calendar month the period touches, as "YYYY-MM", oldest first."""
    start = leak._time(snap["header"]["period"]["from"])
    end = leak._time(snap["header"]["period"]["to"])
    y, m = start.year, start.month
    out = []
    while (y, m) <= (end.year, end.month):
        out.append("%04d-%02d" % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _month(text):
    return text[:7]


def money_by_month(snap):
    """(month, came in cents, fee cents) per month; a fee counts in its own month."""
    keys = months(snap)
    came = dict.fromkeys(keys, 0)
    fee = dict.fromkeys(keys, 0)
    for t in figures.came_in(snap).rows:
        m = _month(t["createdAt"])
        if m in came:
            came[m] += t["amount"]["valueInCents"]
    for f, _c in figures.fees(snap).rows:
        m = _month(f["createdAt"])
        if m in fee:
            fee[m] += abs(f["amount"]["valueInCents"])
    return [(m, came[m], fee[m]) for m in keys]


def stopped_by_month(snap):
    """(month, {class: monthly cents}) per month of each counted order's last activity."""
    keys = months(snap)
    out = {m: dict.fromkeys(classify.CLASSES, 0) for m in keys}
    for cls, rows in leak.stopped_monthly(snap).by_class.items():
        for order, cents in rows:
            m = leak._last_activity_time(order).strftime("%Y-%m")
            if m in out:
                out[m][cls] += cents
    return [(m, out[m]) for m in keys]


def _bin_of(share):
    pct = share * 100
    for lo, hi in FEE_BINS:
        if hi is None or pct <= hi:
            if pct > lo or lo == 0:
                return (lo, hi)
    raise AssertionError(share)


def fee_share_bins(snap):
    """(low, high, count) per fee-share bin, over every contribution with a positive amount."""
    counts = dict.fromkeys(FEE_BINS, 0)
    for s in leak.fee_shares(snap):
        counts[_bin_of(Fraction(s.share))] += 1
    return [(lo, hi, counts[(lo, hi)]) for lo, hi in FEE_BINS]


def fee_share_bin_averages(snap):
    """The average contribution amount in cents per fee-share bin, None for an empty bin."""
    sums = dict.fromkeys(FEE_BINS, 0)
    counts = dict.fromkeys(FEE_BINS, 0)
    for s in leak.fee_shares(snap):
        b = _bin_of(Fraction(s.share))
        sums[b] += s.contribution["amount"]["valueInCents"]
        counts[b] += 1
    return [sums[b] // counts[b] if counts[b] else None for b in FEE_BINS]
