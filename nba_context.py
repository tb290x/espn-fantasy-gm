"""Conservative ESPN NBA per-player minutes and recent-minute production fallback.

Uses ESPN public NBA athlete game logs, not generic fantasy scoring.
Network calls are rate-limited, bounded and cached across all four leagues.
"""
import time
from nba_production import actual_production
from datetime import datetime, timezone

URL = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{id}/gamelog"


def _minutes(text):
    try:
        if text is None or str(text).strip() in ("", "--", "DNP", "N/A"):
            return None
        val = str(text).strip()
        if ":" in val:
            mm, ss = val.split(":", 1)
            return int(mm) + int(ss) / 60
        return float(val)
    except (ValueError, TypeError):
        return None


def parse_gamelog(payload):
    if not isinstance(payload, dict):
        return {"status":"invalid_response"}
    labels = [str(v).upper() for v in payload.get("labels") or []]
    if "MIN" not in labels:
        return {"status":"minutes_column_missing"}
    idx = labels.index("MIN")
    events_index = payload.get("events") or {}
    records = {}
    for group in payload.get("seasonTypes") or []:
        # Do not mix postseason/preseason minutes into current regular season.
        title = str(group.get("displayName","")).lower()
        if "regular" not in title:
            continue
        for category in group.get("categories") or []:
            for row in category.get("events") or []:
                event_id = str(row.get("eventId"))
                stats = row.get("stats") or []
                if idx >= len(stats):
                    continue
                played = _minutes(stats[idx])
                event = events_index.get(event_id) if isinstance(events_index, dict) else {}
                event = event or {}
                iso_date = event.get("gameDate") or event.get("date")
                if played is not None and played > 0 and iso_date:
                    records[event_id] = (iso_date, played)
    rows = sorted(records.values())
    if not rows:
        return {"status":"no_confirmed_minutes"}
    mins = [x[1] for x in rows]
    recent = mins[-5:]
    previous = mins[-10:-5]
    return {"status":"ok", "games_with_minutes":len(mins),
            "avg_minutes":round(sum(mins)/len(mins),2),
            "last_five_avg_minutes":round(sum(recent)/len(recent),2) if len(recent)>=3 else None,
            "previous_five_avg_minutes":round(sum(previous)/len(previous),2) if len(previous)>=3 else None,
            "minutes_change_last_five":round(sum(recent)/len(recent) - sum(previous)/len(previous),2)
                if len(recent)>=3 and len(previous)>=3 else None,
            "last_five_minutes":[round(x,2) for x in recent],
            "source":"ESPN NBA game logs; regular-season minutes only"}


def enrich_minutes(session, leagues, season, max_calls=190):
    """Score dated NBA games for each league's scoring format.

    Process rostered players before free-agent candidates; reuse the same
    NBA API payload for athletes appearing in multiple leagues. Incomplete
    stats always become explicit status flags, never fictitious averages.
    """
    player_refs={}
    # First prioritize every rostered player, then top 35 free agents in each league.
    for league in leagues:
        if league.get("status") != "ok":
            continue
        weights=(league.get("scoring_settings") or {}).get("scoringItems") or []
        for player in league.get("roster") or []:
            if player.get("player_id"):
                player_refs.setdefault(player["player_id"],[]).append((player,weights))
    for league in leagues:
        if league.get("status") != "ok":
            continue
        weights=(league.get("scoring_settings") or {}).get("scoringItems") or []
        for player in ((league.get("free_agents") or {}).get("players") or [])[:35]:
            if player.get("player_id"):
                player_refs.setdefault(player["player_id"],[]).append((player,weights))
    attempted=0
    successful=0
    failures={}
    for player_id, refs in player_refs.items():
        if attempted >= max_calls:
            break
        attempted+=1
        try:
            response=session.get(URL.format(id=player_id),params={"season":season},timeout=18)
            if response.status_code != 200:
                payload=None
                reason=f"http_{response.status_code}"
            else:
                payload=response.json()
                reason=None
        except Exception as exc:
            payload=None
            reason="request_failed_"+type(exc).__name__
        worked=False
        for player,weights in refs:
            prod=player.setdefault("production",{})
            if payload is None:
                outcome={"status":reason}
            else:
                outcome=actual_production(payload,weights,season)
            if outcome.get("status") == "ok":
                # Preserve non-metric descriptive fields but overwrite all
                # questionable aggregates with verified current game values.
                prod.update(outcome)
                prod.pop("warning", None)
                prod.pop("data_issue", None)
                prod["games_played_inferred_from_average"]=None
                worked=True
            else:
                prod.update({
                    "fantasy_total":None, "fantasy_avg":None,
                    "avg_minutes":None,
                    "last_five_fantasy_avg":None, "prior_five_fantasy_avg":None,
                    "recent_trend_delta":None, "last_five_game_points":[],
                    "coverage":"unverified_current_season",
                })
                prod["data_issue"]=outcome
        if worked:
            successful+=1
        else:
            failures[reason or "unparsable_player_gamelog"]=failures.get(reason or "unparsable_player_gamelog",0)+1
        time.sleep(0.2)
    return {
        "source":"ESPN NBA athlete dated regular-season game logs, ESPN league scoring weights",
        "unique_players_seen":len(player_refs),"api_calls":attempted,
        "unique_players_with_verified_production":successful,
        "failure_types":failures, "max_calls":max_calls,
        "note":"All owned rosters, then top 35 per-league free agents; missing games stay unverified.",
    }
