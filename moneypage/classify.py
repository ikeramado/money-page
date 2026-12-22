"""Put every stopped recurring order into one class, with the activities used."""

CHARGE_FAILED = "CHARGE_FAILED"
CANCELLED_BY_CHOICE = "CANCELLED_BY_CHOICE"
PAUSED = "PAUSED"
UNKNOWN = "UNKNOWN"
CLASSES = (CHARGE_FAILED, CANCELLED_BY_CHOICE, PAUSED, UNKNOWN)

STOPPED_STATUSES = ("ERROR", "PAUSED", "EXPIRED", "REJECTED", "DISPUTED", "CANCELLED")
FAILURES = ("PAYMENT_FAILED", "ORDER_PAYMENT_FAILED")


def is_stopped(order):
    return order.get("frequency") != "ONETIME" and order.get("status") in STOPPED_STATUSES


def _sort_key(pair):
    index, activity = pair
    created = activity.get("createdAt")
    if not created:
        return (0, "", index)
    return (1, created, index)


def _ordered(activities):
    """Oldest first; no createdAt is the oldest; ties keep list order."""
    pairs = sorted(enumerate(activities or []), key=_sort_key)
    return [a for _, a in pairs]


def classify(order):
    acts = _ordered(order.get("activities"))
    if not acts:
        return UNKNOWN, []
    last = acts[-1]
    if last.get("type") in FAILURES:
        return CHARGE_FAILED, [last]
    if last.get("type") == "SUBSCRIPTION_CANCELED":
        who = last.get("individualId")
        if who is not None and who in (order.get("fromAccountId"), order.get("createdByAccountId")):
            processed = [i for i, a in enumerate(acts) if a.get("type") == "ORDER_PROCESSED"]
            start = processed[-1] if processed else 0
            if not any(a.get("type") in FAILURES for a in acts[start:]):
                used = [last]
                if processed:
                    used.append(acts[processed[-1]])
                return CANCELLED_BY_CHOICE, used
    elif order.get("status") == "PAUSED":
        return PAUSED, [last]
    return UNKNOWN, [last]


def stopped(snap):
    result = {c: [] for c in CLASSES}
    for order in snap.get("orders", []):
        if is_stopped(order):
            cls, used = classify(order)
            result[cls].append((order, used))
    return result
