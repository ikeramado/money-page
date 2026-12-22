"""Entry point: build the page from a snapshot, or fetch then build."""

import argparse
import os
import sys
import tempfile

from moneypage import fetch, page, snapshot

DEFAULT_SNAPSHOT = "/tmp/moneypage/snapshot.json"
DEFAULT_COLLECTIVE = "webpack"


def _build(snapshot_path, out):
    html = page.render(snapshot.load(snapshot_path))
    os.makedirs(out, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=out, prefix=".index-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(html)
            f.flush()
            os.fsync(f.fileno())
        # mkstemp creates the file 0600; a published page must be readable by
        # the web server and the Pages upload, which may run as another user.
        os.chmod(tmp, 0o644)
        os.replace(tmp, os.path.join(out, "index.html"))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None, fetcher=fetch.fetch_snapshot):
    p = argparse.ArgumentParser(prog="moneypage")
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--snapshot", required=True)
    b.add_argument("--out", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--snapshot", default=DEFAULT_SNAPSHOT)
    r.add_argument("--collective", default=DEFAULT_COLLECTIVE)
    args = p.parse_args(argv)
    try:
        if args.command == "run":
            os.makedirs(os.path.dirname(os.path.abspath(args.snapshot)), exist_ok=True)
            try:
                fetcher(args.collective, args.snapshot)
            except fetch.FetchError as e:
                print("fetch failed: %s" % e, file=sys.stderr)
                return 1
        _build(args.snapshot, args.out)
    except (OSError, ValueError, KeyError) as e:
        print("build failed: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
