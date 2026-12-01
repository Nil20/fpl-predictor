"""Turns team match history (team_xg) into the league table and home/away split.

Both are plain aggregations over each team's per-match rows -- no network
calls, unit-testable against small hand-built fixtures.

Per-match (rate) figures are computed alongside the season totals: once
blank/double gameweeks start happening, teams stop having played the same
number of matches, and raw totals stop being comparable -- a team with 3
away games will out-total one with 1 even at a lower per-match rate. The
fixture ticker bands on the per-match rate for exactly this reason.
"""
from __future__ import annotations

def _fpl_name_lookup(bootstrap: dict) -> dict[str, str]:
    return {t["short_name"]: t["name"] for t in bootstrap["teams"]}


def _per_match(total: float, played: int) -> float:
    return round(total / played, 2) if played else 0.0


def compute_league_table(team_matches: dict[str, list[dict]], bootstrap: dict) -> list[dict]:
    """One row per team: goals, points, and season-to-date xG/xGC (plus
    per-match rates), from team_xg.build_team_matches."""
    name_by_short = _fpl_name_lookup(bootstrap)
    rows = []
    for short, history in team_matches.items():
        played = gf = ga = pts = 0
        xg = xgc = 0.0
        for h in history:
            played += 1
            gf += h["scored"]
            ga += h["missed"]
            pts += h["pts"]
            xg += h["xG"]
            xgc += h["xGA"]
        xg_pm = _per_match(xg, played)
        xgc_pm = _per_match(xgc, played)
        rows.append({
            "team": name_by_short[short],
            "short": short,
            "played": played,
            "GF": gf,
            "GA": ga,
            "GD": gf - ga,
            "xG": round(xg, 2),
            "xGC": round(xgc, 2),
            "xGD": round(xg - xgc, 2),
            "xGPerMatch": xg_pm,
            "xGCPerMatch": xgc_pm,
            "xGDPerMatch": round(xg_pm - xgc_pm, 2),
            "Pts": pts,
        })
    rows.sort(key=lambda r: (-r["Pts"], -r["GD"]))
    return rows


def compute_home_away_split(team_matches: dict[str, list[dict]], bootstrap: dict) -> list[dict]:
    """Per-team xG/xGC, separated by venue (plus per-match rates) -- a
    team's home form can look nothing like its away form."""
    name_by_short = _fpl_name_lookup(bootstrap)
    rows = []
    for short, history in team_matches.items():
        home_xg = home_xgc = away_xg = away_xgc = 0.0
        home_games = away_games = 0
        for h in history:
            if h["h_a"] == "h":
                home_games += 1
                home_xg += h["xG"]
                home_xgc += h["xGA"]
            else:
                away_games += 1
                away_xg += h["xG"]
                away_xgc += h["xGA"]
        home_xg_pm = _per_match(home_xg, home_games)
        home_xgc_pm = _per_match(home_xgc, home_games)
        away_xg_pm = _per_match(away_xg, away_games)
        away_xgc_pm = _per_match(away_xgc, away_games)
        rows.append({
            "team": name_by_short[short],
            "short": short,
            "homeG": home_games,
            "homeXG": round(home_xg, 2),
            "homeXGC": round(home_xgc, 2),
            "homeXGD": round(home_xg - home_xgc, 2),
            "homeXGPerMatch": home_xg_pm,
            "homeXGCPerMatch": home_xgc_pm,
            "homeXGDPerMatch": round(home_xg_pm - home_xgc_pm, 2),
            "awayG": away_games,
            "awayXG": round(away_xg, 2),
            "awayXGC": round(away_xgc, 2),
            "awayXGD": round(away_xg - away_xgc, 2),
            "awayXGPerMatch": away_xg_pm,
            "awayXGCPerMatch": away_xgc_pm,
            "awayXGDPerMatch": round(away_xg_pm - away_xgc_pm, 2),
        })
    rows.sort(key=lambda r: r["short"])
    return rows


# --- Form: recent xG / xGC against the team's own season average.
# "overall" looks at the last 4 games; "home" and "away" at the last 2 at
# that venue, against that venue's season average.
FORM_WINDOWS = {"overall": 4, "home": 2, "away": 2}
# Recent has to beat (or trail) the average by at least this much per game.
# One fixed bar for every team, so the same difference always reads the
# same way on the page.
FORM_GAP = 0.3


def _form_state(recent: float, season: float, higher_is_better: bool) -> str:
    # Judged on the same 2-decimal figures the page shows, so a badge
    # reading 0.30 is always flagged and 0.29 never is.
    gap = round(recent - season, 2)
    if abs(gap) < FORM_GAP:
        return "usual"
    better = gap > 0 if higher_is_better else gap < 0
    return "good" if better else "bad"


def compute_form(team_matches: dict[str, list[dict]]) -> dict[str, dict]:
    """{short: {"atk"|"def": {"overall"|"home"|"away": {state, recent,
    season, games}}}}. Attack compares xG (higher is better), defence xGC
    (lower is better). state is "good", "usual" or "bad", or None while a
    team hasn't played more games (at that venue) than the window holds --
    with nothing before the window there's no average to compare against."""
    form = {}
    for short, history in team_matches.items():
        rows = sorted(history, key=lambda h: h["date"])
        team = {"atk": {}, "def": {}}
        for scope, n in FORM_WINDOWS.items():
            pool = rows if scope == "overall" else [h for h in rows if h["h_a"] == scope[0]]
            recent = pool[-n:]
            for side, key, higher_is_better in (("atk", "xG", True), ("def", "xGA", False)):
                if len(pool) <= n:
                    team[side][scope] = {"state": None, "games": len(pool)}
                    continue
                recent_pm = round(sum(h[key] for h in recent) / n, 2)
                season_pm = round(sum(h[key] for h in pool) / len(pool), 2)
                team[side][scope] = {
                    "state": _form_state(recent_pm, season_pm, higher_is_better),
                    "recent": recent_pm,
                    "season": season_pm,
                    "games": n,
                }
        form[short] = team
    return form
