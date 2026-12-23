"""Extract ESPN Fantasy *write* requests from a HAR capture.

Use it to check a payload that ``espn_fantasy_baseball/writes.py`` builds but nobody
has sent yet (waiver claims and trades): capture a HAR while performing the move in
the browser, run it through here, and compare the printed body to what
``fb <cmd> --dry-run`` produces.

Usage:
    python scripts/inspect_writes.py path/to/capture.har

It prints every POST/PUT/DELETE to a fantasy.espn.com host with its URL, request
headers of interest, and request/response bodies. Cookies are left out and member
ids are masked, because yours is the SWID cookie. A HAR itself is never safe to share.
"""

from __future__ import annotations

import json
import re
import sys
from urllib.parse import urlparse

INTERESTING_HEADERS = {"content-type", "x-fantasy-filter", "x-fantasy-source"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MEMBER_ID = re.compile(r"[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12}")


def show(text: str, limit: int | None = None) -> None:
    print(MEMBER_ID.sub("<member id>", text)[:limit])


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
        show(f"{method}  {url}")
        for h in req.get("headers", []):
            if h["name"].lower() in INTERESTING_HEADERS:
                show(f"  {h['name']}: {h['value']}")
        body = req.get("postData", {}).get("text")
        if body:
            try:
                print("  request body:")
                show("    " + json.dumps(json.loads(body), indent=2).replace("\n", "\n    "))
            except (ValueError, TypeError):
                show(f"  request body (raw): {body}", limit=1000)
        resp = e.get("response", {}).get("content", {}).get("text")
        if resp:
            show(f"  response body: {resp}", limit=600)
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
