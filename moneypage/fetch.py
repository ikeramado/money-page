"""Fetch webpack's transactions and orders from the public GraphQL API.

Standard library only. Read queries only, no key. Nothing is written until
every page is in, and then the snapshot is replaced atomically.
"""

import datetime
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request

from moneypage import snapshot

ENDPOINT = "https://api.opencollective.com/graphql/v2"

# Limits (each loop or wait here is bounded by one of these).
TRIES_PER_REQUEST = 5
MAX_WAIT_SECONDS = 70
DEFAULT_FAILURE_WAIT_SECONDS = 5  # when a failed response names no reset
PAGE_SIZE = 100
MAX_PAGES = 1000  # pages per query; reaching it raises FetchError
REQUEST_TIMEOUT_SECONDS = 60
PERIOD_DAYS = 365
USER_AGENT = "moneypage/0.1"  # the API answers 403 to the default urllib agent

TRANSACTION_KINDS = ["CONTRIBUTION", "PAYMENT_PROCESSOR_FEE", "HOST_FEE"]
RECURRING_STATUSES = [
    "ACTIVE", "ERROR", "PAUSED", "EXPIRED", "REJECTED", "DISPUTED", "CANCELLED",
]

_AMOUNT = "amount { valueInCents currency }"

QUERIES = {
    "transactions": (
        "query Transactions($slug: String!, $limit: Int!, $offset: Int!, "
        "$kind: [TransactionKind], $dateFrom: DateTime, $dateTo: DateTime) {\n"
        "  account(slug: $slug) {\n"
        "    transactions(limit: $limit, offset: $offset, kind: $kind, "
        "dateFrom: $dateFrom, dateTo: $dateTo, includeIncognitoTransactions: false) {\n"
        "      totalCount\n"
        "      nodes { id kind type group isRefund createdAt " + _AMOUNT + " }\n"
        "    }\n"
        "  }\n"
        "}"
    ),
    "recurring_orders": (
        "query RecurringOrders($slug: String!, $limit: Int!, $offset: Int!, "
        "$status: [OrderStatus]) {\n"
        "  account(slug: $slug) {\n"
        "    orders(limit: $limit, offset: $offset, filter: INCOMING, "
        "onlySubscriptions: true, status: $status) {\n"
        "      totalCount\n"
        "      nodes {\n"
        "        id legacyId status frequency createdAt " + _AMOUNT + "\n"
        "        fromAccount { id }\n"
        "        createdByAccount { id }\n"
        "        activities { nodes { type createdAt individual { id } } }\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}"
    ),
    "onetime_orders": (
        "query OnetimeOrders($slug: String!, $limit: Int!, $offset: Int!, "
        "$dateFrom: DateTime, $dateTo: DateTime) {\n"
        "  account(slug: $slug) {\n"
        "    orders(limit: $limit, offset: $offset, filter: INCOMING, "
        "frequency: ONETIME, dateFrom: $dateFrom, dateTo: $dateTo) {\n"
        "      totalCount\n"
        "      nodes {\n"
        "        id legacyId status frequency createdAt " + _AMOUNT + "\n"
        "        fromAccount { id }\n"
        "        createdByAccount { id }\n"
        "        activities { nodes { type createdAt individual { id } } }\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}"
    ),
}

_KEYWORDS = {"query", "fragment", "on"}


class FetchError(Exception):
    """A request never recovered; nothing was written."""


def selected_fields(query):
    """Identifiers left once comments, string literals and parentheses go."""
    text = re.sub(r"#[^\n]*", "", query)
    text = re.sub(r'"(?:\\.|[^"\\])*"', "", text)
    out = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    names = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", "".join(out)))
    return names - _KEYWORDS


def _iso(epoch):
    dt = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _reset_wait(headers, now):
    """Seconds to wait for the reset header, clamped to 0..70; None if absent."""
    if headers is None:
        return None
    raw = headers.get("x-ratelimit-reset")
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    wait = value - now() if value > 1e9 else value
    return min(max(wait, 0), MAX_WAIT_SECONDS)


def _stderr_log(line):
    print(line, file=sys.stderr)


def _request(name, query, variables, offset, endpoint, urlopen, sleep, now, log):
    body = json.dumps({"query": query, "variables": variables}).encode()
    last = "no attempt"
    for attempt in range(1, TRIES_PER_REQUEST + 1):
        req = urllib.request.Request(
            endpoint, data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "User-Agent": USER_AGENT},
        )
        headers = None
        data = None
        try:
            with urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
                headers = resp.headers
                raw = resp.read()
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict) and isinstance(parsed.get("data"), dict):
                data = parsed["data"]
            else:
                last = "empty or not JSON, or no data"
        except urllib.error.HTTPError as e:
            headers = e.headers
            last = "HTTP %s" % e.code
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            last = "connection error: %s" % e
        log("request %s offset %d try %d: %s" % (name, offset, attempt,
                                                 "ok" if data is not None else last))
        if data is not None:
            if headers is not None and headers.get("x-ratelimit-remaining") == "0":
                sleep(_reset_wait(headers, now) or 0)
            return data
        if attempt < TRIES_PER_REQUEST:
            wait = _reset_wait(headers, now)
            sleep(DEFAULT_FAILURE_WAIT_SECONDS if wait is None else wait)
    raise FetchError("query %s at offset %d failed after %d tries: %s"
                     % (name, offset, TRIES_PER_REQUEST, last))


def _paginate(name, extra, collective, endpoint, urlopen, sleep, now, log):
    query = QUERIES[name]
    nodes = []
    offset = 0
    for _ in range(MAX_PAGES):
        variables = dict(extra, slug=collective, limit=PAGE_SIZE, offset=offset)
        data = _request(name, query, variables, offset, endpoint, urlopen, sleep, now, log)
        try:
            connection = data["account"]["orders" if "orders" in name else "transactions"]
            page = connection["nodes"]
            total = connection["totalCount"]
        except (KeyError, TypeError):
            page = total = None
        if (not isinstance(page, list) or isinstance(total, bool)
                or not isinstance(total, int)):
            raise FetchError("query %s at offset %d: response has no %s page"
                             % (name, offset, name))
        _check_nodes(name, offset, page)
        nodes.extend(page)
        offset += len(page)
        if not page or offset >= total:
            return nodes
    raise FetchError("query %s at offset %d: stopped after %d pages"
                     % (name, offset, MAX_PAGES))


def _check_nodes(name, offset, page):
    """Raise FetchError unless every node and its nested parts have the expected shape."""
    def bad(what):
        raise FetchError("query %s at offset %d: %s is not an object" % (name, offset, what))

    for node in page:
        if not isinstance(node, dict):
            bad("a node")
        if not isinstance(node.get("amount"), dict):
            bad("amount")
        if "orders" not in name:
            continue
        acts = node.get("activities")
        if not isinstance(acts, dict) or not isinstance(acts.get("nodes"), list):
            bad("activities")
        for a in acts["nodes"]:
            if not isinstance(a, dict):
                bad("an activity")


def _amount(node):
    a = node.get("amount") or {}
    return {"valueInCents": a.get("valueInCents"), "currency": a.get("currency")}


def _id_of(node, key):
    sub = node.get(key)
    return sub.get("id") if isinstance(sub, dict) else None


def normalise_transaction(node):
    out = {k: node.get(k) for k in snapshot.TRANSACTION_KEYS if k != "amount"}
    out["amount"] = _amount(node)
    return out


def normalise_order(node):
    out = {k: node.get(k) for k in ("id", "legacyId", "status", "frequency", "createdAt")}
    out["amount"] = _amount(node)
    out["fromAccountId"] = _id_of(node, "fromAccount")
    out["createdByAccountId"] = _id_of(node, "createdByAccount")
    out["activities"] = [
        {"type": a.get("type"), "createdAt": a.get("createdAt"),
         "individualId": _id_of(a, "individual")}
        for a in node["activities"]["nodes"]
    ]
    return out


def fetch_snapshot(collective, path, *, endpoint=ENDPOINT, urlopen=urllib.request.urlopen,
                   sleep=time.sleep, now=time.time, log=_stderr_log):
    start = now()
    end = _iso(start)
    begin = _iso(start - PERIOD_DAYS * 86400)
    window = {"dateFrom": begin, "dateTo": end}
    args = (collective, endpoint, urlopen, sleep, now, log)

    txs = _paginate("transactions", dict(window, kind=TRANSACTION_KINDS), *args)
    recurring = _paginate("recurring_orders", {"status": RECURRING_STATUSES}, *args)
    onetime = _paginate("onetime_orders", dict(window), *args)

    orders = []
    seen = set()
    for node in recurring + onetime:
        if node.get("id") in seen:
            continue
        seen.add(node.get("id"))
        orders.append(normalise_order(node))

    snap = {
        "header": {
            "endpoint": endpoint,
            "collective": collective,
            "fetched_at": end,
            "period": {"from": begin, "to": end},
            "currency": "USD",
            "queries": dict(QUERIES),
        },
        "transactions": [normalise_transaction(n) for n in txs],
        "orders": orders,
    }
    snapshot.write_atomic(path, snap)
    log("fetched %d transactions, %d orders in %.1fs"
        % (len(snap["transactions"]), len(orders), now() - start))
    return snap
