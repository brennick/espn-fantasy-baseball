"""Run the ``fb`` command against a made-up league, with no ESPN account and no network.

    python -m demo optimize --days 3
    python -m demo playoff-odds

Every team, player and number here is invented. The responses use the same keys and
nesting as ESPN's, so the tests run against this league too.
"""

from __future__ import annotations

import json
import os
import random
import sys
import tempfile
from dataclasses import dataclass
from typing import Any

import httpx

from espn_fantasy_baseball import EspnFantasyBaseball
from espn_fantasy_baseball.constants import MLB_TEAM_ABBREVS

SEASON = 2026
WEEKS = 21
WEEK = 14  # the matchup week in progress
TODAY = 95  # scoring periods are days, so week 14 is days 92 to 98 and today is its fourth day
MY_TEAM = 1
SWID = "{00000000-0000-0000-0000-000000000000}"

SLOT_COUNTS = {"0": 1, "1": 1, "2": 1, "3": 1, "4": 1, "5": 3, "12": 1, "13": 5, "14": 0, "15": 0,
               "16": 4, "17": 1}
STARTS_PER_DAY = 1.0  # ESPN stores the weekly limit on starts as a daily rate, so this means 7

# name, abbreviation, typical weekly score
TEAMS = {
    1: ("Foul Pole Foxes", "FOX", 268),
    2: ("Bullpen Bakery", "BAKE", 281),
    3: ("Rain Delay Raccoons", "RAIN", 262),
    4: ("Infield Fly Club", "FLY", 257),
    5: ("Seventh Inning Sketch", "SKCH", 274),
    6: ("Warning Track Power", "WTP", 243),
    7: ("Pickle Runners", "PKL", 251),
    8: ("Moonshot Motel", "MOON", 236),
}

C, B1, B2, B3, SS, OF, UTIL, P, SP, RP, BENCH, IL = 0, 1, 2, 3, 4, 5, 12, 13, 14, 15, 16, 17


@dataclass
class DemoPlayer:
    id: int
    name: str
    mlb: str
    plays: tuple[int, ...]  # slots he can fill, besides bench and IL
    projected: float  # projected fantasy points for the season
    slot: int | None = None  # his slot on our roster, or None for a free agent
    starts: tuple[int, ...] = ()  # days he is the probable starter
    injury: str = "ACTIVE"
    owned: float = 60.0


PLAYERS = [
    DemoPlayer(101, "Otis Fennimore", "Sea", (C, UTIL), 288, C),
    DemoPlayer(102, "Dario Plimpton", "Atl", (B1, UTIL), 431, B1),
    DemoPlayer(103, "Wick Hallorann", "Mil", (B2, SS, UTIL), 365, B2),
    DemoPlayer(104, "Benicio Trask", "Hou", (B3, UTIL), 402, B3),
    DemoPlayer(105, "Jory Maddingly", "Bos", (SS, UTIL), 447, SS),
    DemoPlayer(106, "Cassius Verbeek", "SD", (OF, UTIL), 458, OF),
    DemoPlayer(107, "Tobin Achterberg", "ChC", (OF, UTIL), 391, OF),
    DemoPlayer(108, "Rafe Sundqvist", "Phi", (OF, UTIL), 377, OF),
    DemoPlayer(109, "Emory Castellane", "Tex", (B1, OF, UTIL), 349, UTIL),
    DemoPlayer(110, "Nico Farthingale", "Cle", (B2, B3, UTIL), 312, BENCH),
    DemoPlayer(111, "Lyle Quarterman", "Min", (OF, UTIL), 334, BENCH),
    DemoPlayer(112, "August Pellerin", "NYY", (OF, UTIL), 405, IL, injury="TEN_DAY_DL"),
    DemoPlayer(121, "Hollis Abernethy", "LAD", (P, SP), 512, P, starts=(97,)),
    DemoPlayer(122, "Matteo Grindstaff", "Det", (P, SP), 468, P, starts=(94,)),
    DemoPlayer(123, "Soren Applewhite", "Tor", (P, SP), 421, P, starts=(98,)),
    DemoPlayer(124, "Dex Kowalczuk", "StL", (P, RP), 296, P),
    DemoPlayer(125, "Ambrose Tillery", "SF", (P, RP), 271, P),
    DemoPlayer(126, "Cormac Delacruz-Hill", "Pit", (P, SP), 398, BENCH, starts=(96,)),
    DemoPlayer(127, "Ignatius Boone-Rowe", "KC", (P, SP), 355, BENCH, starts=(98,)),
    DemoPlayer(201, "Percival Stroud", "Mia", (P, SP), 330, starts=(96,), owned=41.2),
    DemoPlayer(202, "Linus Overgaard", "Cin", (P, SP), 362, starts=(97,), owned=38.5),
    DemoPlayer(203, "Teague Marchetti", "Bal", (P, SP), 301, starts=(96, 101), owned=22.9),
    DemoPlayer(204, "Bram Halvorsen", "Wsh", (OF, UTIL), 318, owned=35.0),
    DemoPlayer(205, "Desmond Ives", "Col", (B1, UTIL), 296, owned=18.4),
    DemoPlayer(206, "Gideon Ives", "TB", (P, RP), 244, owned=12.7),
]
DAYS_OFF = {96: {"Mil", "Hou"}, 97: {"Mil", "SF"}, 98: {"Sea", "Ari"}}

# the season-wide player list carries only these, not stats or injuries
PLAYER_INDEX_KEYS = {"id", "firstName", "lastName", "fullName", "proTeamId", "defaultPositionId",
                     "eligibleSlots", "droppable", "ownership"}

MLB_IDS = {abbr: team_id for team_id, abbr in MLB_TEAM_ABBREVS.items() if team_id}


def mlb_games(day: int) -> list[dict[str, Any]]:
    """Pair up every MLB team that plays on a day. The pairs rotate from day to day."""
    off = {MLB_IDS[abbr] for abbr in DAYS_OFF.get(day, ())}
    first, *rest = (t for t in sorted(MLB_IDS.values()) if t not in off)
    turn = day % len(rest)
    teams = [first, *rest[turn:], *rest[:turn]]
    half = len(teams) // 2
    return [
        {"id": day * 100 + i, "scoringPeriodId": day, "homeProTeamId": home, "awayProTeamId": away}
        for i, (home, away) in enumerate(zip(teams[:half], reversed(teams[half:]), strict=True))
    ]


GAMES = {day: mlb_games(day) for day in range(1, WEEKS * 7 + 1)}


def _record(wins: int, losses: int, points_for: float, points_against: float) -> dict[str, Any]:
    return {"wins": wins, "losses": losses, "ties": 0, "percentage": wins / (wins + losses),
            "gamesBack": 0.0, "pointsFor": points_for, "pointsAgainst": points_against}


def _season() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Play the season up to today. Returns the schedule and the standings."""
    rng = random.Random(214)  # any seed works, this one makes a close race
    schedule = []
    totals = {t: [0, 0, 0.0, 0.0] for t in TEAMS}  # wins, losses, points for, points against
    order = list(TEAMS)
    for week in range(1, WEEKS + 1):
        days = range(week * 7 - 6, week * 7 + 1)
        for home, away in zip(order[:4], reversed(order[4:]), strict=True):
            game: dict[str, Any] = {"id": len(schedule) + 1, "matchupPeriodId": week,
                                    "playoffTierType": "NONE", "winner": "UNDECIDED"}
            for side, team in (("home", home), ("away", away)):
                game[side] = {"teamId": team, "totalPoints": 0.0, "adjustment": 0.0}
                if week <= WEEK:
                    by_day = {str(day): round(rng.gauss(TEAMS[team][2] / 7, 14) * 2) / 2
                              for day in days if day <= TODAY}
                    game[side]["pointsByScoringPeriod"] = by_day
                    # like ESPN, the total leaves out today until the games are final
                    game[side]["totalPoints"] = sum(
                        points for day, points in by_day.items() if int(day) < TODAY)
            hs, as_ = game["home"]["totalPoints"], game["away"]["totalPoints"]
            for team, scored, allowed in ((home, hs, as_), (away, as_, hs)):
                totals[team][2] += scored
                totals[team][3] += allowed
                if week < WEEK:
                    totals[team][0 if scored > allowed else 1] += 1
            if week < WEEK:
                game["winner"] = "HOME" if hs > as_ else "AWAY"
            schedule.append(game)
        order = [order[0], order[-1], *order[1:-1]]
    ranked = sorted(TEAMS, key=lambda t: (totals[t][0], totals[t][2]), reverse=True)
    best = totals[ranked[0]][0]
    teams = []
    for team, (name, abbrev, _typical) in TEAMS.items():
        record = _record(*totals[team])
        record["gamesBack"] = float(best - totals[team][0])
        teams.append({
            "id": team, "name": name, "abbrev": abbrev, "points": totals[team][2],
            "playoffSeed": ranked.index(team) + 1, "record": {"overall": record},
            "transactionCounter": {"acquisitions": 3, "drops": 3},
        })
    return schedule, teams


def _stats(p: DemoPlayer, points: float) -> dict[str, float]:
    """A plausible stat line, keyed by ESPN's stat ids (see ``constants.py``)."""
    if P not in p.plays:
        return {"2": 0.268, "5": points // 18, "10": points // 9, "17": 0.341, "18": 0.802,
                "20": points // 5, "21": points // 6, "23": points // 40}
    starts = 0.0 if RP in p.plays else points // 14
    return {"32": starts or 60.0, "33": starts, "34": points, "41": 1.18, "47": 3.0 + p.id % 9 / 7,
            "48": points // 2.5, "63": starts // 2}


def _player(p: DemoPlayer) -> dict[str, Any]:
    first, last = p.name.split(" ", 1)
    mlb = MLB_IDS[p.mlb]
    probable = {str(g["id"]): "PROBABLE" for day in p.starts for g in GAMES[day]
                if mlb in (g["homeProTeamId"], g["awayProTeamId"])}
    season = round(p.projected * 0.55)
    return {
        "id": p.id, "firstName": first, "lastName": last, "fullName": p.name, "proTeamId": mlb,
        "defaultPositionId": 11 if RP in p.plays else 1 if SP in p.plays else p.plays[0] + 2,
        "eligibleSlots": [*p.plays, BENCH, IL], "active": True, "droppable": True,
        "injured": p.injury != "ACTIVE", "injuryStatus": p.injury,
        "ownership": {"percentOwned": p.owned}, "starterStatusByProGame": probable,
        "stats": [
            {"id": f"{source}0{SEASON}", "seasonId": SEASON, "scoringPeriodId": 0,
             "statSourceId": source, "statSplitTypeId": 0, "appliedTotal": points,
             "stats": _stats(p, points)}
            for source, points in ((0, float(season)), (1, float(p.projected)))
        ],
    }


class DemoLeague:
    """Answers the client's requests from memory and remembers lineup changes."""

    def __init__(self) -> None:
        self.schedule, self.teams = _season()
        self.moves: list[tuple[int, int, int]] = []  # (day, player, slot), oldest first
        self.posted: list[dict[str, Any]] = []

    def client(self) -> EspnFantasyBaseball:
        return EspnFantasyBaseball(1, SEASON, swid=SWID, espn_s2="demo",
                                   transport=httpx.MockTransport(self.respond))

    def lineup(self, day: int) -> dict[int, int]:
        """Slots on a day. A change carries forward to later days, as it does on ESPN."""
        slots = {p.id: p.slot for p in PLAYERS if p.slot is not None}
        slots.update({player: slot for since, player, slot in self.moves if since <= day})
        return slots

    def respond(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return self._transaction(json.loads(request.content))
        path, query = request.url.path, request.url.params
        views = set(query.get_list("view"))
        if path.endswith("/news/players"):
            return httpx.Response(200, json={"feed": []})
        if path.endswith("/flb/games"):
            return httpx.Response(200, json={"events": []})
        if path.endswith("/players"):
            return httpx.Response(200, json=[
                {k: v for k, v in _player(p).items() if k in PLAYER_INDEX_KEYS} for p in PLAYERS])
        if "/leagues/" not in path:
            if "proTeamSchedules_wl" in views:
                return httpx.Response(200, json={"settings": {"proTeams": self._mlb_teams()}})
            return httpx.Response(200, json={"currentScoringPeriod": {"id": TODAY}})
        day = int(query.get("scoringPeriodId", TODAY))
        wanted = json.loads(request.headers.get("x-fantasy-filter", "{}")).get("players", {})
        return httpx.Response(200, json=self.league(views, day, wanted))

    def league(
        self, views: set[str], day: int = TODAY, wanted: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """The league endpoint. As on ESPN, each view adds its own part of the answer."""
        body: dict[str, Any] = {
            "id": 1, "gameId": 1, "seasonId": SEASON, "segmentId": 0, "scoringPeriodId": day,
            "status": {"currentMatchupPeriod": WEEK, "latestScoringPeriod": TODAY,
                       "isActive": True},
        }
        if "mSettings" in views:
            body["settings"] = {
                "name": "Made-up League", "size": len(TEAMS),
                "rosterSettings": {
                    "lineupSlotCounts": SLOT_COUNTS,
                    "lineupSlotStatLimits": {"22": {"statId": 33, "limitValue": STARTS_PER_DAY}},
                },
                "scheduleSettings": {"matchupPeriodCount": WEEKS, "playoffTeamCount": 4},
                "scoringSettings": {"scoringType": "H2H_POINTS"},
                "draftSettings": {"type": "SNAKE"}, "tradeSettings": {"revisionHours": 24},
            }
        if views & {"mTeam", "mStandings"}:
            body["teams"] = [dict(team) for team in self.teams]
            body["members"] = [{"id": f"member-{t}", "displayName": f"manager{t}"} for t in TEAMS]
        if "mRoster" in views:
            body.setdefault("teams", [{"id": team} for team in TEAMS])
            body["teams"][MY_TEAM - 1]["roster"] = {"entries": self._entries(day)}
        if views & {"mSchedule", "mMatchupScore"}:
            body["schedule"] = self.schedule
        if "mDraftDetail" in views:
            body["draftDetail"] = {"drafted": True, "picks": [
                {"overallPickNumber": i + 1, "roundId": i // 8 + 1, "teamId": i % 8 + 1,
                 "playerId": p.id, "keeper": False, "bidAmount": 0}
                for i, p in enumerate(PLAYERS)]}
        if "mTransactions2" in views:
            body["transactions"] = []
        if views & {"kona_player_info", "kona_playercard"}:
            body["players"] = self._search(wanted or {})
        return body

    def _entries(self, day: int) -> list[dict[str, Any]]:
        lineup = self.lineup(day)
        return [
            {"playerId": p.id, "lineupSlotId": lineup[p.id], "injuryStatus": "NORMAL",
             "playerPoolEntry": {"id": p.id, "onTeamId": MY_TEAM, "player": _player(p)}}
            for p in PLAYERS if p.id in lineup
        ]

    def _search(self, wanted: dict[str, Any]) -> list[dict[str, Any]]:
        found = sorted(PLAYERS, key=lambda p: -p.owned)
        if "filterIds" in wanted:
            found = [p for p in found if p.id in wanted["filterIds"]["value"]]
        if "filterStatus" in wanted:
            found = [p for p in found if p.slot is None]
        if "filterSlotIds" in wanted:
            found = [p for p in found if set(p.plays) & set(wanted["filterSlotIds"]["value"])]
        return [
            {"id": p.id, "onTeamId": 0 if p.slot is None else MY_TEAM, "player": _player(p),
             "status": "FREEAGENT" if p.slot is None else "ONTEAM"}
            for p in found[: wanted.get("limit")]
        ]

    def _mlb_teams(self) -> list[dict[str, Any]]:
        return [
            {"id": team, "abbrev": abbrev, "proGamesByScoringPeriod": {
                str(day): mine for day, games in GAMES.items()
                if (mine := [g for g in games if team in (g["homeProTeamId"], g["awayProTeamId"])])
            }}
            for abbrev, team in MLB_IDS.items()
        ]

    def _transaction(self, body: dict[str, Any]) -> httpx.Response:
        if body["type"] not in ("ROSTER", "FUTURE_ROSTER"):
            return httpx.Response(400, json={"messages": ["The demo only takes lineup changes"]})
        self.posted.append(body)
        self.moves += [(body["scoringPeriodId"], item["playerId"], item["toLineupSlotId"])
                       for item in body["items"]]
        return httpx.Response(200, json={"status": "EXECUTED"})


def main(argv: list[str] | None = None) -> int:
    # Set before the CLI is imported, so it never reads or writes a real config file.
    os.environ.update(
        ESPN_FB_CONFIG_DIR=os.path.join(tempfile.gettempdir(), "espn-fantasy-baseball-demo"),
        ESPN_LEAGUE_ID="1", ESPN_SEASON_ID=str(SEASON), ESPN_TEAM_ID=str(MY_TEAM),
        ESPN_SWID=SWID, ESPN_S2="demo",
    )
    from espn_fantasy_baseball.cli import main as cli

    league = DemoLeague()
    cli._client = lambda _cfg: league.client()
    random.seed(SEASON)  # the same playoff odds on every run
    return cli.main(argv)


if __name__ == "__main__":
    sys.exit(main())
