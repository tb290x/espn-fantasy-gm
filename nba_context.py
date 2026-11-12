"""Conservative ESPN NBA per-player minutes and recent-minute production fallback.

Uses ESPN public NBA athlete game logs, not generic fantasy scoring.
Network calls are rate-limited, bounded and cached across all four leagues.
"""
import time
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


def enrich_minutes(session, leagues, season, max_calls=95):
    """Fetch missing NBA minutes for all rostered players + top 12 free agents/league.

    Cached by ESPN player ID; leaves fantasy FPPG and game scoring entirely
    untouched. Delays requests and stops after a hard limit.
    """
    player_refs = {}
    for league in leagues:
        if league.get("status") != "ok":
            continue
        for player in league.get("roster") or []:
            if player.get("player_id"):
                player_refs.setdefault(player["player_id"],[]).append(player)
        for player in ((league.get("free_agents") or {}).get("players") or [])[:12]:
            if player.get("player_id"):
                player_refs.setdefault(player["player_id"],[]).append(player)
    attempts, covered, missing = 0, 0, 0
    for player_id, refs in player_refs.items():
        if all((p.get("production") or {}).get("avg_minutes") is not None for p in refs):
            covered += 1
            continue
        if attempts >= max_calls:
            break
        attempts += 1
        try:
            r = session.get(URL.format(id=player_id), params={"season":season}, timeout=18)
            if r.status_code != 200:
                parsed={"status":f"http_{r.status_code}"}
            else:
                parsed=parse_gamelog(r.json())
        except Exception as exc:
            parsed={"status":"request_failed_" + type(exc).__name__}
        for player in refs:
            prod = player.setdefault("production",{})
            player["nba_minutes_context"] = parsed
            if prod.get("avg_minutes") is None and parsed.get("status") == "ok":
                prod["avg_minutes"] = parsed["avg_minutes"]
                prod["avg_minutes_source"] = "ESPN NBA game logs"
        if parsed.get("status") == "ok":
            covered += 1
        else:
            missing += 1
        time.sleep(0.9)
    return {"source":"ESPN NBA athlete game logs",
            "unique_players_seen":len(player_refs),
            "api_calls":attempts,
            "covered_or_previously_known":covered,
            "unavailable_or_failed":missing,
            "max_calls":max_calls,
            "note":"Fallback covers own roster and top 12 free-agent candidates per league; fantasy scoring always stays league-specific."}
