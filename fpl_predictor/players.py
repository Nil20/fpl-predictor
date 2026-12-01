"""Per-player numbers for the My Team tab, worked out at build time.

The page turns these into expected points per fixture (see the My Team
script in the template); here we only boil each player down to rates:
how much of the time they play, and their xG / xA per 90, for the whole
season and for their club's last few games (form).
"""
from __future__ import annotations

RECENT_GAMES = 4          # club games that count as "recent" (form)
MIN_SEASON_MINUTES = 270  # per-90 rates over fewer minutes are mostly noise
MIN_RECENT_MINUTES = 180  # below this, recent form isn't shown or used
MIN_RECORD_MINUTES = 450  # season points per 90 over fewer minutes are mostly noise
RECENT_WEIGHT = 0.7       # how much recent minutes outweigh the season's


def _num(value) -> float:
    """FPL sends many numbers as strings ("3.21") and some as null."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _per90(total: float, minutes: float, floor: float) -> float:
    return round(total / max(minutes, floor) * 90, 3) if minutes > 0 else 0.0


def build_players(bootstrap: dict, fpl_fixtures: list[dict], histories: dict[str, list[dict]]) -> list[dict]:
    """One compact row per player (short keys keep the page small):

    id, n (name), t (club), p (1 GK, 2 DEF, 3 MID, 4 FWD), c (price, £m),
    st (FPL status), ch (chance of playing next round, % or null),
    nw (injury/suspension news), o (ownership %), f (FPL form: points a
    game over the last 30 days), pp (season FPL points per 90: the proven
    record, bonus included), bn (bonus points per 90), ep (FPL's own
    expected points for the next gameweek), m (share of the club's
    minutes played, recent games weighted more), g / a (season xG / xA per
    90), rg / ra (the same over the club's last RECENT_GAMES, null if too
    few minutes), sv (saves per 90), dc (defensive contributions per 90,
    null if FPL doesn't publish it).
    """
    short_by_id = {t["id"]: t["short_name"] for t in bootstrap["teams"]}

    finished = sorted(
        (f for f in fpl_fixtures if f.get("finished")),
        key=lambda f: f.get("kickoff_time") or "",
    )
    games: dict[int, list[int]] = {}
    for f in finished:
        for team in (f["team_h"], f["team_a"]):
            games.setdefault(team, []).append(f["id"])

    rows = []
    for e in bootstrap["elements"]:
        if e.get("element_type") not in (1, 2, 3, 4):
            continue
        team_games = games.get(e["team"], [])
        recent_ids = set(team_games[-RECENT_GAMES:])
        played = [r for r in histories.get(str(e["id"]), []) if r["fixture"] in recent_ids]
        recent_min = sum(r["minutes"] for r in played)
        recent_xg = sum(_num(r.get("expected_goals")) for r in played)
        recent_xa = sum(_num(r.get("expected_assists")) for r in played)

        minutes = _num(e.get("minutes"))
        season_share = minutes / (90 * len(team_games)) if team_games else 0.0
        recent_share = recent_min / (90 * len(recent_ids)) if recent_ids else 0.0
        share = RECENT_WEIGHT * recent_share + (1 - RECENT_WEIGHT) * season_share
        has_recent = recent_min >= MIN_RECENT_MINUTES
        dc = e.get("defensive_contribution")

        rows.append({
            "id": e["id"],
            "n": e["web_name"],
            "t": short_by_id[e["team"]],
            "p": e["element_type"],
            "c": e["now_cost"] / 10,
            "st": e.get("status", "a"),
            "ch": e.get("chance_of_playing_next_round"),
            "nw": (e.get("news") or "")[:90],
            "o": round(_num(e.get("selected_by_percent")), 1),
            "f": round(_num(e.get("form")), 1),
            "pp": _per90(_num(e.get("total_points")), minutes, MIN_RECORD_MINUTES),
            "bn": _per90(_num(e.get("bonus")), minutes, MIN_RECORD_MINUTES),
            "ep": round(_num(e.get("ep_next")), 1) if e.get("ep_next") is not None else None,
            "m": round(min(share, 1.0), 3),
            "g": _per90(_num(e.get("expected_goals")), minutes, MIN_SEASON_MINUTES),
            "a": _per90(_num(e.get("expected_assists")), minutes, MIN_SEASON_MINUTES),
            "rg": _per90(recent_xg, recent_min, MIN_RECENT_MINUTES) if has_recent else None,
            "ra": _per90(recent_xa, recent_min, MIN_RECENT_MINUTES) if has_recent else None,
            "sv": _per90(_num(e.get("saves")), minutes, MIN_SEASON_MINUTES),
            "dc": _per90(_num(dc), minutes, MIN_SEASON_MINUTES) if dc is not None else None,
        })
    rows.sort(key=lambda r: r["id"])
    return rows
