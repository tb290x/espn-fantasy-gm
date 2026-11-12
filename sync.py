"""Read-only ESPN Fantasy Basketball sync for roster, matchup and waiver analysis.

Uses unofficial ESPN API endpoints; verify returned scoring/projection fields.
Never reads or prints credential values. Never makes transactions.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from analytics import player_production, pro_team_abbr_map, matchup_dates, fetch_nba_schedule, build_week_analysis
from nba_context import enrich_minutes

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
BASE = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{season}/segments/0/leagues/{league_id}"
VIEWS = ("mTeam", "mRoster", "mSettings", "mMatchupScore")
FREE_AGENT_LIMIT = 100


def cookies():
    s2, swid = os.getenv("ESPN_S2"), os.getenv("ESPN_SWID")
    return {"espn_s2": s2, "SWID": swid} if s2 and swid else {}


def fetch_json(session, url, *, params=None, headers=None):
    for attempt in range(3):
        try:
            response = session.get(url, params=params, headers=headers, cookies=cookies(), timeout=35)
            if response.status_code in (401, 403):
                return None, "private_or_forbidden"
            if response.status_code == 404:
                return None, "not_found_or_season_unavailable"
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict) and any(
                d.get("type") == "AUTH_LEAGUE_NOT_VISIBLE" for d in data.get("details", [])
            ):
                return None, "private_or_forbidden"
            return data, "ok"
        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                return None, "request_failed_" + type(exc).__name__
            time.sleep(2 ** attempt)
    return None, "unknown"


def team_name(team):
    return " ".join(filter(None, [team.get("location"), team.get("nickname")])).strip() or team.get("name") or f"Team {team.get('id')}"


def roster_entries(team):
    players = []
    for entry in (team.get("roster") or {}).get("entries", []):
        pool = entry.get("playerPoolEntry") or {}
        player = pool.get("player") or {}
        players.append({
            "player_id": player.get("id") or entry.get("playerId"),
            "name": player.get("fullName"),
            "pro_team_id": player.get("proTeamId"),
            "injury_status": player.get("injuryStatus"),
            "lineup_slot_id": entry.get("lineupSlotId"),
            "eligible_slot_ids": player.get("eligibleSlots", []),
            "applied_stat_total": pool.get("appliedStatTotal"),
            "production": player_production(player, pool),

        })
    return players


def matchup_for(data, league, target):
    period = (data.get("status") or {}).get("currentMatchupPeriod")
    schedule = data.get("schedule") or []
    match = next(
        (m for m in schedule
         if m.get("matchupPeriodId") == period
         and league["team_id"] in ((m.get("home") or {}).get("teamId"), (m.get("away") or {}).get("teamId"))),
        None
    )
    if match is None:
        return {"status": "no_current_matchup", "matchup_period": period}
    is_home = (match.get("home") or {}).get("teamId") == league["team_id"]
    us = match.get("home") if is_home else match.get("away")
    them = match.get("away") if is_home else match.get("home")
    opp_id = (them or {}).get("teamId")
    opp = next((t for t in data.get("teams", []) if t.get("id") == opp_id), None)
    def score(side):
        side = side or {}
        return {
            "team_id": side.get("teamId"),
            "total_points": side.get("totalPoints"),
            "projected_total_live": side.get("totalProjectedPointsLive"),
        }
    return {
        "status": "ok", "matchup_period": period,
        "scoring_period": data.get("scoringPeriodId"),
        "winner": match.get("winner"),
        "my_side": "home" if is_home else "away",
        "my_score": score(us),
        "opponent_score": score(them),
        "opponent_name": team_name(opp) if opp else f"Team {opp_id}",
        "opponent_roster": roster_entries(opp) if opp else [],
        "opponent_roster_status": "ok" if opp and (opp.get("roster") or {}).get("entries") is not None else "unavailable",
    }


def free_agents(session, league):
    url = BASE.format(**league)
    # Separate league-specific query: do not accidentally treat rostered players as free agents.
    query_filter = {
        "players": {
            "filterStatus": {"value": ["FREEAGENT", "WAIVERS"]},
            "limit": FREE_AGENT_LIMIT,
            "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
        }
    }
    result, status = fetch_json(
        session, url,
        params=[("view", "kona_player_info")],
        headers={"X-Fantasy-Filter": json.dumps(query_filter, separators=(",", ":"))},
    )
    if status != "ok":
        return {"status": status, "players": []}
    if not isinstance(result, dict) or not isinstance(result.get("players"), list):
        return {"status": "unexpected_response_no_player_pool", "players": []}
    players = []
    for row in result["players"]:
        player = row.get("player") or (row.get("playerPoolEntry") or {}).get("player") or {}
        # ESPN payloads may include owned players despite a server-side filter; exclude them.
        owned = row.get("onTeamId")
        if owned not in (None, 0, -1):
            continue
        players.append({
            "player_id": player.get("id") or row.get("id"),
            "name": player.get("fullName"),
            "pro_team_id": player.get("proTeamId"),
            "injury_status": player.get("injuryStatus"),
            "eligible_slot_ids": player.get("eligibleSlots", []),
            "percent_owned": player.get("ownership", {}).get("percentOwned") if isinstance(player.get("ownership"), dict) else None,
            "on_team_id": owned,
            "availability_status": (row.get("status") or row.get("playerPoolStatus")),
            "production": player_production(player, row.get("playerPoolEntry") or {}, league["season"]),

        })
    return {"status": "ok", "count": len(players), "players": players, "limit": FREE_AGENT_LIMIT,
            "note": "Top available-player sample, not necessarily the full waiver pool. Verify individual availability before acting."}


def summarize(data, league, session):
    target = next((team for team in data["teams"] if team.get("id") == league["team_id"]), None)
    if target is None:
        return {"status": "team_id_not_found", "available_team_ids": [t.get("id") for t in data["teams"]]}
    settings = data.get("settings") or {}
    matchup = matchup_for(data, league, target)
    agents = free_agents(session, league)
    return {
        "status": "ok",
        "team_name": team_name(target),
        "roster": roster_entries(target),
        "roster_count": len(roster_entries(target)),
        "league_name": settings.get("name"),
        "scoring_settings": settings.get("scoringSettings", {}),
        "roster_settings": settings.get("rosterSettings", {}),
        "acquisition_settings": settings.get("acquisitionSettings", {}),
        "my_transaction_counter": target.get("transactionCounter", {}),
        "schedule_settings": {
            "matchupPeriods": (settings.get("scheduleSettings") or {}).get("matchupPeriods", {}),
            "matchupPeriodLength": (settings.get("scheduleSettings") or {}).get("matchupPeriodLength"),
        },
        "record": target.get("record", {}),
        "scoring_period": data.get("scoringPeriodId"),
        "matchup_period": (data.get("status") or {}).get("currentMatchupPeriod"),
        "current_matchup": matchup,
        "free_agents": agents,
    }


def reject_impossible_season_stats(item):
    """A player cannot have more played games than elapsed daily scoring periods.

    ESPN may include prior-season aggregate rows or projection-like rows in
    'actual' arrays. Quarantine inconsistent totals instead of calling them
    current season statistics.
    """
    period = item.get("scoring_period")
    if not isinstance(period, int) or period <= 0:
        return
    players = (item.get("roster") or []) + ((item.get("free_agents") or {}).get("players") or [])
    for player in players:
        production = player.get("production") or {}
        games = production.get("games_played_inferred_from_average")
        if games is not None and games > period:
            production.update({
                "fantasy_total":None,
                "fantasy_avg":None,
                "avg_minutes":None,
                "coverage":"rejected_inconsistent_season_game_count",
                "warning":f"ESPN aggregate implied {games} games but scoring period is {period}; aggregate is not verified current season data."
            })


def main():
    leagues = json.loads((ROOT / "leagues.json").read_text(encoding="utf-8"))
    report = {"synced_at_utc": datetime.now(timezone.utc).isoformat(), "season": 2027, "leagues": []}
    with requests.Session() as session:
        session.headers.update({"Accept": "application/json", "User-Agent": "FantasyRosterMonitor/1.1"})
        for league in leagues:
            url = BASE.format(**league)
            data, status = fetch_json(session, url, params=[("view", view) for view in VIEWS])
            if status == "ok" and (not isinstance(data, dict) or not isinstance(data.get("teams"), list)):
                status = "unexpected_response_no_teams"
            item = {**league, **(summarize(data, league, session) if status == "ok" else {"status": status})}
            if item.get("status") == "ok":
                reject_impossible_season_stats(item)
            report["leagues"].append(item)
            fa = item.get("free_agents", {})
            match = item.get("current_matchup", {})
            print(f"{item.get('league_name', league['label'])}: {item['status']}"
                  f" | roster={item.get('roster_count', 0)}"
                  f" | free_agents={fa.get('status', 'none')}({fa.get('count', 0)})"
                  f" | matchup={match.get('status', 'none')}")
            time.sleep(1)
    # Fill missing minutes with conservative ESPN NBA game-log lookups, once
    # per unique player across leagues. All future comparisons remain based
    # on each league's ESPN scoring rules.
    with requests.Session() as nba_session:
        report["nba_minutes_feed"] = enrich_minutes(nba_session, report["leagues"], 2027)
    # Do not expose undated prior-year ESPN aggregates as valid production.
    # Only scored and dated current-season game logs may populate performance
    # metrics, including the free agents beyond the top-35 API sample.
    for league in report["leagues"]:
        if league.get("status") != "ok":
            continue
        all_players = (league.get("roster") or []) + ((league.get("free_agents") or {}).get("players") or [])
        for player in all_players:
            metrics = player.get("production") or {}
            if metrics.get("coverage") != "dated_current_season_game_logs":
                for key in ("fantasy_total", "fantasy_avg", "avg_minutes",
                            "last_five_fantasy_avg", "prior_five_fantasy_avg",
                            "recent_trend_delta"):
                    metrics[key] = None
                metrics["last_five_game_points"] = []
                metrics["coverage"] = "missing_verified_current_season_game_log"
    # ESPN fantasy pro team IDs must be mapped from ESPN season metadata,
    # never guessed from numeric identifiers.
    season_url = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/2027"
    with requests.Session() as analytics_session:
        pro_data, pro_status = fetch_json(analytics_session, season_url, params={"view":"proTeamSchedules_wl"})
    pro_map = pro_team_abbr_map(pro_data) if pro_status == "ok" else {}
    report["sources"] = {
        "pro_team_mapping": {"status":pro_status, "mapped_team_count":len(pro_map)},
        "pro_team_abbreviations": {str(k):v for k,v in pro_map.items()},
        "nba_schedule":"ESPN public NBA scoreboard",
        "player_production":"ESPN fantasy actual stats; null when unverified",
    }
    periods_by_league = {}
    date_union = set()
    for item in report["leagues"]:
        if item.get("status") != "ok":
            continue
        period = matchup_dates(item.get("schedule_settings"),
                               item.get("matchup_period"),
                               item.get("scoring_period"))
        periods_by_league[item["league_id"]] = period
        date_union.update(period.get("full_matchup_dates") or period.get("dates") or [])
    if date_union:
        with requests.Session() as schedule_session:
            schedule = fetch_nba_schedule(schedule_session, sorted(date_union))
    else:
        schedule = {"status":"unavailable", "dates":{}, "errors":["no verified matchup dates"]}
    report["nba_schedule"] = {"status":schedule["status"], "days":schedule.get("dates"), "errors":schedule.get("errors")}
    for item in report["leagues"]:
        if item.get("status") != "ok":
            continue
        item["week_analysis"] = build_week_analysis(
            item, periods_by_league.get(item["league_id"], {"status":"missing", "dates":[]}),
            pro_map, schedule
        )
        pcount = sum(bool(p.get("production",{}).get("fantasy_avg") is not None)
                     for p in item.get("roster", []))
        performance = [p.get("production") or {} for p in item.get("roster",[])]
        fa_performance = [p.get("production") or {} for p in (item.get("free_agents") or {}).get("players",[])]
        item["data_quality"] = {
            "roster_fantasy_avg_coverage":sum(p.get("fantasy_avg") is not None for p in performance),
            "roster_current_total_coverage":sum(p.get("fantasy_total") is not None for p in performance),
            "roster_avg_minutes_coverage":sum(p.get("avg_minutes") is not None for p in performance),
            "roster_last_five_coverage":sum(p.get("last_five_fantasy_avg") is not None for p in performance),
            "roster_count":len(performance),
            "free_agents_fantasy_avg_coverage":sum(p.get("fantasy_avg") is not None for p in fa_performance),
            "free_agents_count":len(fa_performance),
            "week_status":item["week_analysis"].get("status"),
            "recommendation_ready":(
                item["week_analysis"].get("status") == "ok"
                and all(p.get("fantasy_avg") is not None for p in performance)
                and all(p.get("avg_minutes") is not None for p in performance)
                and all(p.get("last_five_fantasy_avg") is not None for p in performance)
            ),
            "notes":"When recommendation_ready is false, present partial comparisons only; never claim full four-factor validation."
        }
        print(f"  {item.get('league_name')}: week={item['week_analysis'].get('status')}"
              f" | performance_coverage={pcount}/{item.get('roster_count',0)}")
    OUT.mkdir(exist_ok=True)
    output = OUT / "fantasy_snapshot.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Snapshot: {output}")
    # On partial ESPN/API failure preserve previous published successful snapshot.
    # Extra analytics coverage is reported explicitly and cannot pass as verified.
    return 0 if all(
        item["status"] == "ok" and item.get("free_agents", {}).get("status") == "ok"
        and item.get("current_matchup", {}).get("status") == "ok"
        for item in report["leagues"]
    ) else 1


if __name__ == "__main__":
    sys.exit(main())
