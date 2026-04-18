"""Player news endpoints on site.api.espn.com.

These weren't captured with response bodies in the initial HAR, so the model
is modeled loosely from general ESPN news shapes plus `extra='allow'` — the
unknown keys survive via `model_extra`.
"""

from __future__ import annotations

from typing import Any

from espn_fantasy_baseball.models._base import FantasyModel


class NewsItem(FantasyModel):
    id: int | None = None
    type: str | None = None
    headline: str | None = None
    description: str | None = None
    published: str | None = None
    last_modified: str | None = None
    byline: str | None = None
    links: dict[str, Any] | None = None
    categories: list[dict[str, Any]] | None = None
    images: list[dict[str, Any]] | None = None
    premium: bool | None = None


class SitePlayersNews(FantasyModel):
    feed: list[NewsItem] | None = None
    result_count: int | None = None
    status: str | None = None
    timestamp: str | None = None
