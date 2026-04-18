"""Extract test fixtures from a HAR capture.

One JSON file per unique (host, path, view-combination). Skips 304/empty
responses and non-JSON content.

Usage:
    python scripts/extract_fixtures.py path/to/capture.har

Output goes to tests/fixtures/ and is gitignored by default.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def main(har_path: str) -> int:
    har_file = Path(har_path)
    if not har_file.exists():
        print(f"error: {har_path} not found", file=sys.stderr)
        return 2

    out_dir = Path(__file__).parent.parent / "tests" / "fixtures"
    out_dir.mkdir(parents=True, exist_ok=True)

    har = json.loads(har_file.read_text())
    seen: set[str] = set()
    written = 0

    for entry in har["log"]["entries"]:
        req = entry["request"]
        resp = entry["response"]
        if req["method"] != "GET" or resp["status"] != 200:
            continue
        ct = next(
            (h["value"] for h in resp["headers"] if h["name"].lower() == "content-type"),
            "",
        )
        if "json" not in ct.lower():
            continue
        text = resp.get("content", {}).get("text")
        if not text:
            continue
        try:
            parsed = json.loads(text)
        except Exception:
            continue

        u = urlparse(req["url"])
        if "espn" not in u.netloc:
            continue

        qs = parse_qs(u.query)
        views = sorted(qs.get("view", []))
        path = re.sub(r"/\d{4,}", "/{id}", u.path)
        sig = f"{u.netloc} {path}" + (f" {'+'.join(views)}" if views else "")
        if sig in seen:
            continue
        seen.add(sig)

        safe = re.sub(r"[^a-z0-9]+", "_", sig.lower()).strip("_")[:120]
        (out_dir / f"{safe}.json").write_text(json.dumps(parsed, indent=2))
        written += 1

    print(f"Wrote {written} fixtures to {out_dir}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
