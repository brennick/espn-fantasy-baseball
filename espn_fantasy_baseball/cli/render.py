"""Tiny stdlib-only output helpers (tables, key/value blocks, JSON).

Deliberately dependency-free so the SDK keeps its two-package footprint.
Columns auto-size to content; numeric-looking columns right-align.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterable, Sequence
from typing import Any

Row = Sequence[Any]


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        # trim trailing zeros but keep meaningful precision
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _is_numeric(s: str) -> bool:
    if not s:
        return False
    try:
        float(s.replace(",", "").replace("-", "", 1))
        return True
    except ValueError:
        return False


def table(headers: Sequence[str], rows: Iterable[Row]) -> str:
    """Render an aligned text table. Empty rows → '(none)'."""
    str_rows = [[_cell(c) for c in row] for row in rows]
    if not str_rows:
        return "(none)"
    ncols = len(headers)
    widths = [len(h) for h in headers]
    for row in str_rows:
        for i in range(ncols):
            if i < len(row):
                widths[i] = max(widths[i], len(row[i]))
    # right-align a column if every non-empty cell looks numeric
    right = [
        all(_is_numeric(row[i]) for row in str_rows if i < len(row) and row[i])
        for i in range(ncols)
    ]

    def fmt(cells: Sequence[str]) -> str:
        out = []
        for i in range(ncols):
            c = cells[i] if i < len(cells) else ""
            out.append(c.rjust(widths[i]) if right[i] else c.ljust(widths[i]))
        return "  ".join(out).rstrip()

    sep = "  ".join("-" * w for w in widths)
    lines = [fmt(list(headers)), sep]
    lines.extend(fmt(row) for row in str_rows)
    return "\n".join(lines)


def kv(pairs: dict[str, Any], *, indent: int = 0) -> str:
    """Render a key/value block with aligned keys."""
    items = [(k, _cell(v)) for k, v in pairs.items()]
    if not items:
        return "(none)"
    width = max(len(k) for k, _ in items)
    pad = " " * indent
    return "\n".join(f"{pad}{k.ljust(width)}  {v}" for k, v in items)


def heading(text: str) -> str:
    return f"\n{text}\n{'=' * len(text)}"


def as_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, default=str, sort_keys=False)


def echo(text: str = "") -> None:
    print(text)


def warn(text: str) -> None:
    print(text, file=sys.stderr)
