"""The fetcher: rate limit, retries, nameless snapshot."""

import http.server
import json
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

from moneypage import fetch, snapshot

FIXTURES = Path(__file__).resolve().parent / "fixtures"
RESPONSES = json.loads((FIXTURES / "api_responses.json").read_text())
FORBIDDEN_FIELDS = {"name", "slug", "imageUrl", "avatar", "email", "emails", "logo"}
NAMES = ["Ada Example", "ada-example", "Bob Example", "bob-example",
         "Hosty Example", "hosty-example", "ada@example.invalid", "example.invalid"]


def query_name(query):
    for name, text in fetch.QUERIES.items():
        if query == text:
            return name
    return "unknown"


class FakeServer:
    """A fake API; `script(n, name, offset)` returns (headers, body bytes)."""

    def __init__(self, script):
        self.requests = []
        self.agents = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                req = json.loads(self.rfile.read(length))
                outer.agents.append(self.headers.get("User-Agent"))
                name = query_name(req["query"])
                outer.requests.append((name, req["variables"]["offset"], req))
                headers, body = script(len(outer.requests), name, req["variables"]["offset"])
                self.send_response(200)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d/graphql/v2" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def count(self, name):
        return len([r for r in self.requests if r[0] == name])


def valid(name):
    return json.dumps(RESPONSES[name]).encode()


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "snapshot.json"
        self.sleeps = []
        self.logs = []

    def run_fetch(self, script):
        server = FakeServer(script)
        self.addCleanup(server.close)
        self.server = server
        return fetch.fetch_snapshot(
            "webpack", str(self.path), endpoint=server.url,
            sleep=self.sleeps.append, log=self.logs.append)

    def test_recovers_after_two_empty_bodies(self):
        def script(n, name, offset):
            if n <= 2:
                return {"x-ratelimit-limit": "10", "x-ratelimit-remaining": "0",
                        "x-ratelimit-reset": "30"}, b""
            return {}, valid(name)

        snap = self.run_fetch(script)
        self.assertEqual(self.server.count("transactions"), 3)
        self.assertEqual(self.sleeps, [30, 30])
        self.assertTrue(all(s <= 70 for s in self.sleeps))
        self.assertEqual(snapshot.load(self.path), snap)
        self.assertEqual(len(snap["transactions"]), 2)
        self.assertTrue(self.logs[-1].startswith("fetched 2 transactions, 2 orders in "))

    def test_five_failures_raise_and_keep_old_snapshot(self):
        old = b'{"old": true}\n'
        self.path.write_bytes(old)
        with self.assertRaises(fetch.FetchError) as ctx:
            self.run_fetch(lambda n, name, offset: ({}, b"<html>not json</html>"))
        self.assertEqual(self.server.count("transactions"), 5)
        self.assertEqual(len(self.server.requests), 5)
        self.assertIn("transactions", str(ctx.exception))
        self.assertIn("offset 0", str(ctx.exception))
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual([p.name for p in Path(self.dir.name).iterdir()], ["snapshot.json"])

    def test_long_reset_is_clamped_to_70(self):
        reset = str(int(time.time()) + 300)

        def script(n, name, offset):
            return {"x-ratelimit-remaining": "0", "x-ratelimit-reset": reset}, valid(name)

        self.run_fetch(script)
        self.assertEqual(len(self.sleeps), 3)
        self.assertEqual(self.sleeps, [70, 70, 70])

    def test_endless_pages_stop_at_max_pages(self):
        endless = {"data": {"account": {"transactions": {
            "totalCount": 10 ** 9, "nodes": [{"id": "t", "amount": {}}]}}}}
        with unittest.mock.patch.object(fetch, "MAX_PAGES", 3):
            with self.assertRaises(fetch.FetchError) as ctx:
                self.run_fetch(lambda n, name, offset: ({}, json.dumps(endless).encode()))
        self.assertEqual(self.server.count("transactions"), 3)
        self.assertIn("transactions", str(ctx.exception))
        self.assertIn("offset 3", str(ctx.exception))
        self.assertFalse(self.path.exists())

    def test_bad_total_count_raises_fetch_error(self):
        bad = {"data": {"account": {"transactions": {"totalCount": None, "nodes": []}}}}
        with self.assertRaises(fetch.FetchError) as ctx:
            self.run_fetch(lambda n, name, offset: ({}, json.dumps(bad).encode()))
        self.assertIn("offset 0", str(ctx.exception))
        self.assertFalse(self.path.exists())

    def test_selected_fields(self):
        self.assertNotIn("slug", fetch.selected_fields(
            "query Q($slug: String!) { account(slug: $slug) { id } }"))
        got = fetch.selected_fields(
            "query Q($slug: String!) { account(slug: $slug) { name fromAccount { slug } } }")
        self.assertIn("name", got)
        self.assertIn("slug", got)
        self.assertNotIn("query", got)

    def test_snapshot_is_nameless(self):
        snap = self.run_fetch(lambda n, name, offset: ({}, valid(name)))
        header = snap["header"]
        self.assertEqual(header["endpoint"], self.server.url)
        self.assertEqual(header["collective"], "webpack")
        self.assertIn("fetched_at", header)
        self.assertEqual(set(header["period"]), {"from", "to"})
        self.assertEqual(set(header["queries"]), set(fetch.QUERIES))
        self.assertTrue(header["queries"])
        for text in header["queries"].values():
            self.assertEqual(fetch.selected_fields(text) & FORBIDDEN_FIELDS, set())
            self.assertNotIn('"', text)
        for req in self.server.requests:
            self.assertEqual(req[2]["variables"]["slug"], "webpack")
        dumped = json.dumps(snap)
        for name in NAMES:
            self.assertNotIn(name, dumped)
        self.assertNotIn("extraField", dumped)
        self.assertEqual(len(snap["orders"]), 2)
        self.assertEqual(snap["orders"][0]["activities"][0]["individualId"], "a1")

    def test_sends_user_agent_and_no_refund_kind(self):
        self.run_fetch(lambda n, name, offset: ({}, valid(name)))
        self.assertTrue(self.server.agents)
        self.assertEqual(set(self.server.agents), {"moneypage/0.1"})
        tx = [r for r in self.server.requests if r[0] == "transactions"][0][2]
        self.assertNotIn("REFUND", tx["variables"]["kind"])
        self.assertEqual(tx["variables"]["kind"],
                         ["CONTRIBUTION", "PAYMENT_PROCESSOR_FEE", "HOST_FEE"])

    def test_activities_are_a_collection_and_are_flattened(self):
        for text in (fetch.QUERIES["recurring_orders"], fetch.QUERIES["onetime_orders"]):
            self.assertIn("activities { nodes {", text)
        snap = self.run_fetch(lambda n, name, offset: ({}, valid(name)))
        acts = snap["orders"][0]["activities"]
        self.assertEqual(acts, [{"type": "SUBSCRIPTION_CANCELED",
                                 "createdAt": "2026-05-01T00:00:00Z", "individualId": "a1"}])

    def assert_bad_page(self, mutate, name, what):
        def script(n, qname, offset):
            resp = json.loads(valid(qname))
            if qname == name:
                mutate(resp)
            return {}, json.dumps(resp).encode()

        with self.assertRaises(fetch.FetchError) as ctx:
            self.run_fetch(script)
        self.assertIn(name, str(ctx.exception))
        self.assertIn("offset 0", str(ctx.exception))
        self.assertIn(what, str(ctx.exception))
        self.assertFalse(self.path.exists())

    def test_node_not_object_raises(self):
        def m(r):
            r["data"]["account"]["transactions"]["nodes"][0] = "oops"
        self.assert_bad_page(m, "transactions", "a node")

    def test_amount_not_object_raises(self):
        def m(r):
            r["data"]["account"]["transactions"]["nodes"][0]["amount"] = 5
        self.assert_bad_page(m, "transactions", "amount")

    def test_activities_not_collection_raises(self):
        def m(r):
            r["data"]["account"]["orders"]["nodes"][0]["activities"] = []
        self.assert_bad_page(m, "recurring_orders", "activities")

    def test_activity_not_object_raises(self):
        def m(r):
            r["data"]["account"]["orders"]["nodes"][0]["activities"]["nodes"] = [3]
        self.assert_bad_page(m, "recurring_orders", "an activity")

    def test_default_endpoint_in_header(self):
        urls = []

        class Resp:
            headers = {}

            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return self.body

        def fake_urlopen(req, timeout=None):
            urls.append(req.full_url)
            req_body = json.loads(req.data)
            return Resp(valid(query_name(req_body["query"])))

        snap = fetch.fetch_snapshot("webpack", str(self.path), urlopen=fake_urlopen,
                                    sleep=self.sleeps.append, log=self.logs.append)
        self.assertTrue(urls)
        self.assertEqual(set(urls), {"https://api.opencollective.com/graphql/v2"})
        self.assertEqual(snap["header"]["endpoint"],
                         "https://api.opencollective.com/graphql/v2")


class FixtureSnapshotTest(unittest.TestCase):
    def test_every_record_has_exactly_the_whitelisted_keys(self):
        snap = snapshot.load(FIXTURES / "snapshot.json")
        self.assertTrue(snap["transactions"])
        self.assertTrue(snap["orders"])
        tx_keys = {"id", "kind", "type", "group", "isRefund", "createdAt", "amount"}
        order_keys = {"id", "legacyId", "status", "frequency", "createdAt", "amount",
                      "fromAccountId", "createdByAccountId", "activities"}
        for t in snap["transactions"]:
            self.assertEqual(set(t), tx_keys)
            self.assertEqual(set(t["amount"]), {"valueInCents", "currency"})
        for o in snap["orders"]:
            self.assertEqual(set(o), order_keys)
            for a in o["activities"]:
                self.assertEqual(set(a), {"type", "createdAt", "individualId"})


if __name__ == "__main__":
    unittest.main()
