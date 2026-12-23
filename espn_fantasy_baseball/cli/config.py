"""Configuration: league/team identity and ESPN cookies.

Resolution order (highest priority first):
  1. Explicit ``--league/--season/--team`` flags on the command.
  2. Environment variables (``ESPN_LEAGUE_ID``, ``ESPN_SEASON_ID``,
     ``ESPN_TEAM_ID``, ``ESPN_SWID``, ``ESPN_S2``).
  3. The config file at ``~/.config/espn-fantasy-baseball/config.toml``.

The config file may contain the ``espn_s2`` / ``swid`` cookies, so only its owner can
read it and ``config show`` never prints them in full.
"""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG_DIR = Path(
    os.environ.get("ESPN_FB_CONFIG_DIR")
    or (Path.home() / ".config" / "espn-fantasy-baseball")
)
CONFIG_PATH = CONFIG_DIR / "config.toml"

_FIELDS = ("league_id", "season_id", "team_id", "swid", "espn_s2")


@dataclass
class Config:
    league_id: int | None = None
    season_id: int | None = None
    team_id: int | None = None
    swid: str | None = None
    espn_s2: str | None = None

    @property
    def authed(self) -> bool:
        return bool(self.swid and self.espn_s2)


class ConfigError(RuntimeError):
    """Raised when required configuration is missing."""


def _from_file() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open("rb") as fh:
        return tomllib.load(fh)


def _from_env() -> dict:
    out: dict = {}
    if v := os.environ.get("ESPN_LEAGUE_ID"):
        out["league_id"] = int(v)
    if v := os.environ.get("ESPN_SEASON_ID"):
        out["season_id"] = int(v)
    if v := os.environ.get("ESPN_TEAM_ID"):
        out["team_id"] = int(v)
    if v := os.environ.get("ESPN_SWID"):
        out["swid"] = v
    if v := os.environ.get("ESPN_S2"):
        out["espn_s2"] = v
    return out


def load(
    *,
    league_id: int | None = None,
    season_id: int | None = None,
    team_id: int | None = None,
) -> Config:
    """Merge file → env → explicit overrides into a single Config."""
    data = _from_file()
    data.update(_from_env())
    if league_id is not None:
        data["league_id"] = league_id
    if season_id is not None:
        data["season_id"] = season_id
    if team_id is not None:
        data["team_id"] = team_id
    return Config(**{k: data.get(k) for k in _FIELDS})


def save(cfg: Config) -> Path:
    """Write a Config to the config file, readable only by its owner."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# espn-fantasy-baseball config — contains session cookies, keep private", ""]
    for key in _FIELDS:
        val = getattr(cfg, key)
        if val is None:
            continue
        if isinstance(val, int):
            lines.append(f"{key} = {val}")
        else:
            escaped = str(val).replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'{key} = "{escaped}"')
    # mkstemp creates the file with 0600 permissions, so there is no moment when it is open
    fd, tmp = tempfile.mkstemp(dir=CONFIG_DIR)
    with os.fdopen(fd, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, CONFIG_PATH)
    return CONFIG_PATH


def update(**changes: object) -> Config:
    """Patch existing file config with non-None changes and persist it."""
    data = _from_file()
    for key, val in changes.items():
        if val is not None:
            data[key] = val
    cfg = Config(**{k: data.get(k) for k in _FIELDS})
    save(cfg)
    return cfg


def redacted(cfg: Config) -> dict:
    """Config as a dict with cookie values masked, for display."""
    out = asdict(cfg)
    for key in ("swid", "espn_s2"):
        val = out.get(key)
        if val:
            out[key] = f"<set:{len(str(val))} chars>"
    return out


def hide_swid(text: str, cfg: Config) -> str:
    """Mask the SWID cookie, which ESPN uses as the member id in requests and responses."""
    if not cfg.swid:
        return text
    bare = cfg.swid.strip("{}")
    return text.replace("{" + bare + "}", "<your SWID>").replace(bare, "<your SWID>")


def require_league(cfg: Config) -> tuple[int, int]:
    """Return (league_id, season_id) or raise a helpful ConfigError."""
    if cfg.league_id is None or cfg.season_id is None:
        raise ConfigError(
            "league_id and season_id are required. Set them with:\n"
            "  fb config set --league <id> --season <year>\n"
            "or via ESPN_LEAGUE_ID / ESPN_SEASON_ID environment variables."
        )
    return cfg.league_id, cfg.season_id


def require_team(cfg: Config) -> int:
    if cfg.team_id is None:
        raise ConfigError(
            "team_id is required for this command. Set your team with:\n"
            "  fb config set --team <id>\n"
            "(run `fb teams` to find your team id)."
        )
    return cfg.team_id


def require_auth(cfg: Config) -> None:
    if not cfg.authed:
        raise ConfigError(
            "This command needs ESPN credentials (private league / write access).\n"
            "Set them with:\n"
            "  fb config set --swid '{...}' --s2 '<espn_s2 cookie>'\n"
            "Find both in your browser at fantasy.espn.com → DevTools → "
            "Application → Cookies."
        )
