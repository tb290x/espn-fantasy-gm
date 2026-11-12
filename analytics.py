"""Fantasy GM analytics: league-specific player production and matchup-week capacity.

Sources: ESPN Fantasy unofficial league/player stats and ESPN NBA scoreboard.
Unverified data is null, never invented. No transactions are performed.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NBA_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
LOCAL_TZ = ZoneInfo("America/Chicago")
BENCH_ID = 12
IR_IDS = {13, 14, 15}
BLOCKED_INJURIES = {"OUT", "INJURY_RESERVE", "SUSPENDED", "DOUBTFUL"}
SLOT_NAMES = {"0":"PG","1":"SG","2":"SF","3":"PF","4":"C","5":"G","6":"F","11":"UTIL"}
NBA_ABBR_ALIASES = {"PHO":"PHX","GS":"GSW","NO":"NOP","NY":"NYK","SA":"SAS","UTAH":"UTA","UTH":"UTA","BKN":"BKN","BRK":"BKN"}
def _normalize_abbr(value):
    code = str(value or "").upper()
    return NBA_ABBR_ALIASES.get(code, code)


def _number(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _round(x):
    return round(x, 2) if x is not None else None


def player_production(player, pool=None, season=None):
    """Use ESPN league-weighted appliedTotal, never generic fantasy scoring.

    ESPN stats includes aggregated season (scoringPeriodId 0) and sometimes
    daily actual records (positive scoringPeriodId). Only count distinct
    played days when a playing-time/game signal exists.
    """
    pool = pool or {}
    stats = player.get("stats") or pool.get("stats") or []
    actual = [s for s in stats if isinstance(s, dict)
              and s.get("statSourceId", s.get("statTypeId")) == 0
              and (season is None or s.get("seasonId") in (None, season))]
    season_row = next((s for s in actual if s.get("scoringPeriodId") == 0 and s.get("statSplitTypeId") in (None, 0)), None)
    daily = {}
    for s in actual:
        period = s.get("scoringPeriodId")
        if isinstance(period, int) and period > 0 and s.get("statSplitTypeId") in (None, 1):
            daily[period] = s
    played = []
    for period, s in sorted(daily.items()):
        raw = s.get("stats") or s.get("appliedStats") or {}
        mins = _number(raw.get("40", raw.get(40))) if isinstance(raw, dict) else None
        points = _number(s.get("appliedTotal"))
        # A 0-point DNP should not count as a played game.
        if (mins is not None and mins > 0) or (mins is None and points is not None and points != 0):
            played.append((period, points, mins))
    season_total = _number((season_row or {}).get("appliedTotal"))
    if season_total is None:
        season_total = _number(pool.get("totalPoints"))
    if season_total is None and played and all(v[1] is not None for v in played):
        season_total = sum(v[1] for v in played)
    gp = len(played) or None
    espn_season_avg = _number((season_row or {}).get("appliedAverage"))
    # ESPN typically provides an authoritative season appliedAverage, which
    # avoids requiring a complete daily-game history in mRoster.
    inferred_gp = None
    if season_total is not None and espn_season_avg and espn_season_avg > 0:
        candidate = season_total / espn_season_avg
        if 1 <= candidate <= 100 and abs(candidate-round(candidate)) < 0.08:
            inferred_gp = int(round(candidate))
    season_gp = inferred_gp or gp

    # When daily games are absent we cannot safely assume the denominator.
    season_minutes = None
    if season_row:
        raw = season_row.get("stats") or season_row.get("appliedStats") or {}
        if isinstance(raw, dict):
            season_minutes = _number(raw.get("40", raw.get(40)))
    valid_mins = [v[2] for v in played if v[2] is not None]
    mpg = (season_minutes / season_gp if season_minutes is not None and season_gp
           else sum(valid_mins)/len(valid_mins) if gp and len(valid_mins) == gp else None)
    scored = [v[1] for v in played if v[1] is not None]
    recent = scored[-5:]
    recent_avg = sum(recent)/len(recent) if len(recent) >= 3 else None
    prev = scored[-10:-5]
    prev_avg = sum(prev)/len(prev) if len(prev) >= 3 else None
    return {
        "fantasy_total": _round(season_total),
        "games_played_verified": gp,
        "games_played_inferred_from_average": inferred_gp,
        "fantasy_avg": _round(espn_season_avg if espn_season_avg is not None else (season_total/gp if season_total is not None and gp else None)),
        "avg_minutes": _round(mpg),
        "last_five_fantasy_avg": _round(recent_avg),
        "prior_five_fantasy_avg": _round(prev_avg),
        "recent_trend_delta": _round(recent_avg-prev_avg) if recent_avg is not None and prev_avg is not None else None,
        "last_five_game_points": [_round(v) for v in recent],
        "source": "ESPN fantasy league-weighted actual stats",
        "coverage": "ESPN_season_average" if espn_season_avg is not None else ("verified_daily_games" if gp else "missing_average_and_daily_games"),
    }


def pro_team_abbr_map(pro_data):
    """Map ESPN fantasy proTeamId -> NBA abbreviation from the same ESPN season."""
    settings = (pro_data or {}).get("settings") or {}
    pro_teams = settings.get("proTeams") or (pro_data or {}).get("proTeams") or []
    mapping = {}
    for team in pro_teams:
        if not isinstance(team, dict):
            continue
        name = team.get("abbrev") or team.get("abbreviation")
        if name and isinstance(team.get("id"), int):
            mapping[team["id"]] = _normalize_abbr(name)
    # NO hand-built cross-provider ID mapping. Missing team means unknown.
    return mapping


def matchup_dates(schedule_settings, matchup_period, current_scoring_period, today=None):
    """Build the actual calendar week(s), not the raw fantasy scoring-period map.

    NBA ESPN matchupPeriods may map weekly periods (4 -> [4]) while
    scoringPeriodId represents the 24th *day*. Treat matchupPeriodLength=1
    as one Monday-Sunday matchup. This calendar inference is valid only for
    weekly H2H NBA formats. A nonstandard multiweek matchup is marked
    unverified rather than silently guessed.
    """
    today = today or datetime.now(LOCAL_TZ).date()
    settings = schedule_settings or {}
    length = settings.get("matchupPeriodLength")
    periods = settings.get("matchupPeriods") or {}
    indexed = periods.get(str(matchup_period), periods.get(matchup_period, []))
    if length != 1 or not isinstance(indexed,list) or len(indexed) != 1:
        return {"status":"nonstandard_matchup_calendar_requires_verification",
                "dates":[],"matchup_period":matchup_period,
                "matchup_period_length":length,"period_map":indexed}
    # NBA regular-season weekly ESPN matchups use Monday-Sunday.
    monday = today - timedelta(days=today.weekday())
    full_dates = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    remaining_dates = [d for d in full_dates if d >= today.isoformat()]
    return {"status":"ok", "dates":remaining_dates, "full_matchup_dates":full_dates,
            "matchup_period":matchup_period, "matchup_period_length":length,
            "date_alignment":"NBA weekly H2H Monday-Sunday inferred from matchupPeriodLength=1; confirm league-specific exception"}

def fetch_nba_schedule(session, dates):
    """ESPN public scoreboard, with no fantasy authentication cookies."""
    result, errors = {}, []
    for day in dates:
        try:
            r = session.get(NBA_SCOREBOARD, params={"dates":day.replace("-", ""), "limit":100}, timeout=25)
            r.raise_for_status()
            payload = r.json()
            if not isinstance(payload.get("events"), list):
                errors.append(day + ": no events array")
                continue
            teams = set()
            for event in payload["events"]:
                competitors = ((event.get("competitions") or [{}])[0].get("competitors") or [])
                for c in competitors:
                    abbr = (c.get("team") or {}).get("abbreviation")
                    if abbr:
                        teams.add(_normalize_abbr(abbr))
            result[day] = sorted(teams)
        except Exception as exc:
            errors.append(day + ": " + type(exc).__name__)
    return {"status":"ok" if len(result) == len(dates) else "partial", "dates":result,
            "errors":errors, "source":"ESPN NBA public scoreboard"}


def _slots(settings):
    counts = (settings or {}).get("lineupSlotCounts") or {}
    return [int(k) for k, n in counts.items()
            if int(k) not in {BENCH_ID, *IR_IDS} for _ in range(int(n))]


def _can_start(player):
    return (player.get("lineup_slot_id") not in IR_IDS
            and player.get("injury_status") not in BLOCKED_INJURIES)


def _scheduled(player, day, nba_schedule, pro_map):
    abbr = pro_map.get(player.get("pro_team_id"))
    return abbr is not None and abbr in nba_schedule.get(day, [])


def _max_matching(players, slots):
    """Maximum cardinality assignment to exact ESPN-eligible lineup slots."""
    assigned = {}
    # Standard augmenting-path matching (use stable indices).
    def augment(i, visited):
        for j, slot in enumerate(slots):
            if j in visited or slot not in players[i].get("eligible_slot_ids", []):
                continue
            visited.add(j)
            if j not in assigned or augment(assigned[j], visited):
                assigned[j] = i
                return True
        return False
    return sum(1 for i in range(len(players)) if augment(i, set()))


def daily_capacity(roster, settings, dates, schedule_by_date, pro_map):
    slots = _slots(settings)
    rows = []
    mapped = sum(1 for p in roster if p.get("pro_team_id") in pro_map)
    for day in dates:
        players = [p for p in roster if _scheduled(p, day, schedule_by_date, pro_map)]
        eligible = [p for p in players if _can_start(p)]
        starters = [p for p in eligible if p.get("lineup_slot_id") not in (BENCH_ID, *IR_IDS)]
        # Starters are based on current lineup state; they are NOT a future-day lineup forecast.
        rows.append({
            "date":day,
            "rostered_scheduled":len(players),
            "healthy_or_uncertain_scheduled":len(eligible),
            "max_eligible_scoring_appearances":_max_matching(eligible, slots),
            "current_lineup_scheduled":len(starters),
            "uncertain_injury_count":sum(p.get("injury_status") in ("DAY_TO_DAY", "QUESTIONABLE") for p in players),
        })
    return {"days":rows, "total_rostered_games":sum(r["rostered_scheduled"] for r in rows),
            "total_max_eligible_appearances":sum(r["max_eligible_scoring_appearances"] for r in rows),
            "mapped_players":mapped, "roster_count":len(roster),
            "interpretation":"Best-case capacity under today's eligibility/injury labels; not locked starts, availability guarantee, or a lineup forecast."}


def scenario_delta(roster, free_agents, settings, dates, sched, pro_map, max_candidates=35):
    """Evaluate same-league eligible add/drop combinations, not an auto-claim decision."""
    initial = daily_capacity(roster, settings, dates, sched, pro_map)
    candidates = [p for p in free_agents if p.get("availability_status") == "FREEAGENT"][:max_candidates]
    results = []
    for add in candidates:
        if not add.get("eligible_slot_ids") or add.get("injury_status") in BLOCKED_INJURIES:
            continue
        for drop in roster:
            if drop.get("name") == add.get("name"):
                continue
            after = [p for p in roster if p.get("player_id") != drop.get("player_id")] + [add]
            capacity = daily_capacity(after, settings, dates, sched, pro_map)
            delta = [a["max_eligible_scoring_appearances"] - b["max_eligible_scoring_appearances"]
                     for a, b in zip(capacity["days"], initial["days"])]
            # No speculative projected points when FPPG not established.
            results.append({
                "add":add.get("name"), "drop":drop.get("name"),
                "day_deltas":[{"date":day,"change":v} for day, v in zip(dates, delta)],
                "week_max_eligible_delta":sum(delta),
                "first_day_delta":delta[0] if delta else 0,
                "add_fantasy_avg":(add.get("production") or {}).get("fantasy_avg"),
                "drop_fantasy_avg":(drop.get("production") or {}).get("fantasy_avg"),
                "note":"Illustrative schedule/slot effect; transaction, lineup locks, health and actual production must be checked.",
            })
    results.sort(key=lambda d:(d["week_max_eligible_delta"],d["first_day_delta"]),reverse=True)
    return {"status":"ok", "top_schedule_options":results[:12], "evaluated_pairs":len(results),
            "warning":"Not ranked by four-factor production because incomplete player stats can bias selection."}


def build_week_analysis(league, schedule_data, pro_map, nba_schedule):
    settings = league.get("roster_settings") or {}
    matchup = league.get("current_matchup") or {}
    dates = schedule_data.get("dates") or []
    if (schedule_data.get("status") != "ok" or nba_schedule.get("status") != "ok"
        or len(pro_map) < 30 or not dates):
        return {"status":"unverified_week_data", "period":schedule_data, "schedule_status":nba_schedule.get("status"),
                "mapped_pro_teams":len(pro_map)}
    mine = daily_capacity(league.get("roster",[]),settings,dates,nba_schedule["dates"],pro_map)
    theirs = daily_capacity(matchup.get("opponent_roster",[]),settings,dates,nba_schedule["dates"],pro_map)
    by_day = [{
        "date":day,
        "my_scheduled":my["rostered_scheduled"],
        "opponent_scheduled":op["rostered_scheduled"],
        "my_max_eligible":my["max_eligible_scoring_appearances"],
        "opponent_max_eligible":op["max_eligible_scoring_appearances"],
        "eligible_advantage":my["max_eligible_scoring_appearances"]-op["max_eligible_scoring_appearances"],
        "my_current_lineup_scheduled":my["current_lineup_scheduled"],
        "opponent_current_lineup_scheduled":op["current_lineup_scheduled"],
    } for day, my, op in zip(dates,mine["days"],theirs["days"])]
    # Prior days cannot be reconstructed from today's roster snapshot.
    full_dates = schedule_data.get("full_matchup_dates") or dates
    past_dates = [day for day in full_dates if day not in dates]
    past_rows = [
        {"date":day,
         "my_rostered_now_with_game_that_day":sum(_scheduled(p, day, nba_schedule["dates"], pro_map)
             for p in league.get("roster", [])),
         "opponent_rostered_now_with_game_that_day":sum(_scheduled(p, day, nba_schedule["dates"], pro_map)
             for p in matchup.get("opponent_roster", []))}
        for day in past_dates if day in nba_schedule.get("dates", {})
    ]
    scenarios = scenario_delta(league.get("roster",[]),
                               (league.get("free_agents") or {}).get("players",[]),
                               settings,dates,nba_schedule["dates"],pro_map)
    return {"status":"ok", "days":by_day, "full_matchup_dates":full_dates,
            "past_days_current_roster_schedule_only":past_rows,
            "my_remaining_max_eligible":mine["total_max_eligible_appearances"],
            "opponent_remaining_max_eligible":theirs["total_max_eligible_appearances"],
            "remaining_max_eligible_advantage":mine["total_max_eligible_appearances"]-theirs["total_max_eligible_appearances"],
            "my_rostered_scheduled_games":mine["total_rostered_games"],
            "opponent_rostered_scheduled_games":theirs["total_rostered_games"],
            "add_drop_schedule_scenarios":scenarios,
            "warning":"Capacity is based on today's rosters, statuses and slot eligibility; injuries, transactions, locks and future lineup changes can alter realized scoring appearances."}
