"""Extract ESPN Fantasy *write* requests from a HAR capture.

The read SDK was reverse-engineered from captured traffic; the write payloads
(lineup / add / drop / waiver / trade) in ``espn_fantasy_baseball/writes.py``
follow ESPN's documented web-app protocol but have NOT been confirmed against a
real transaction. This script closes that gap: capture a HAR while performing a
move in the browser, run it through here, and compare the printed body to what
``fb <cmd> --dry-run`` produces.

Usage:
    python scripts/inspect_writes.py path/to/capture.har

It prints every POST/PUT/DELETE to a fantasy.espn.com host with its full URL,
request headers of interest, and request/response bodies — nothing else, so it's
safe to paste here (it does NOT print cookies).
"""

from __future__ import annotations

import json
import sys
from urllib.parse import urlparse

INTERESTING_HEADERS = {"content-type", "x-fantasy-filter", "x-fantasy-source"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def main(path: str) -> int:
    with open(path) as fh:
        har = json.load(fh)
    entries = har.get("log", {}).get("entries", [])
    hits = 0
    for e in entries:
        req = e["request"]
        method = req["method"].upper()
        url = req["url"]
        host = urlparse(url).netloc
        if method not in WRITE_METHODS or "fantasy.espn.com" not in host:
            continue
        # skip analytics/telemetry hosts that aren't the fantasy API
        if not (host.startswith("lm-api") or host.startswith("fantasy")):
            continue
        hits += 1
        print("=" * 78)
        print(f"{method}  {url}")
        for h in req.get("headers", []):
            if h["name"].lower() in INTERESTING_HEADERS:
                print(f"  {h['name']}: {h['value']}")
        body = req.get("postData", {}).get("text")
        if body:
            try:
                print("  request body:")
                print("    " + json.dumps(json.loads(body), indent=2).replace("\n", "\n    "))
            except (ValueError, TypeError):
                print(f"  request body (raw): {body[:1000]}")
        resp = e.get("response", {}).get("content", {}).get("text")
        if resp:
            print(f"  response body: {resp[:600]}")
    if not hits:
        print("No fantasy write requests found in this HAR.")
        print("Make sure you performed an actual roster move while recording,")
        print("and exported the HAR *with* request bodies.")
        return 1
    print("=" * 78)
    print(f"{hits} write request(s) found.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python scripts/inspect_writes.py <capture.har>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
