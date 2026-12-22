"""The snapshot file: load it, write it atomically."""

import json
import os
import tempfile

TRANSACTION_KEYS = ("id", "kind", "type", "group", "isRefund", "createdAt", "amount")
ORDER_KEYS = (
    "id", "legacyId", "status", "frequency", "createdAt", "amount",
    "fromAccountId", "createdByAccountId", "activities",
)
ACTIVITY_KEYS = ("type", "createdAt", "individualId")
AMOUNT_KEYS = ("valueInCents", "currency")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_atomic(path, snap):
    """Write to a temp file in the same folder, then os.replace it over path."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".snapshot-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(snap, f, indent=1, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
