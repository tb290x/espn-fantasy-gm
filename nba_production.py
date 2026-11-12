"""Calculate current fantasy production from dated regular-season NBA game logs.

Do not trust undated ESPN fantasy aggregates or mix projections / prior seasons.
The scoring weights come from the connected ESPN league's scoringSettings.
"""
from datetime import datetime, timezone, date

# ESPN Fantasy Basketball stat IDs (do not use football/baseball IDs).
STAT_TO_FIELD = {
    0:"PTS", 1:"BLK", 2:"STL", 3:"AST", 4:"OREB", 5:"DREB",
    6:"REB", 11:"TO", 13:"FGM", 14:"FGA", 15:"FTM", 16:"FTA",
    17:"3PM", 18:"3PA", 40:"MIN",
}
REQUIRED = {"PTS", "BLK", "STL", "AST", "REB", "TO", "FGM", "FGA", "FTM", "FTA", "3PM"}
ALIASES = {
    "3PT":"3PM/3PA","3P":"3PM/3PA","3PT FG":"3PM/3PA",
    "FG":"FGM/FGA", "FT":"FTM/FTA",
    "STL":"STL", "BLK":"BLK", "AST":"AST", "REB":"REB",
    "PTS":"PTS", "TO":"TO", "TOV":"TO",
    "MIN":"MIN", "OREB":"OREB", "DREB":"DREB",
    "3PM":"3PM", "3PA":"3PA", "FGM":"FGM",
    "FGA":"FGA", "FTM":"FTM", "FTA":"FTA",
}


def _float(value):
    try:
        if value is None or str(value) in ("--", "DNP", "", "-"):
            return None
        return float(value)
    except (TypeError,ValueError):
        return None


def _date(text):
    if not isinstance(text,str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z","+00:00")).date()
    except ValueError:
        return None


def _parse_row(labels, values):
    metrics={}
    for label, raw in zip(labels, values):
        name=ALIASES.get(str(label).upper().strip())
        if not name:
            continue
        if name == "MIN" and isinstance(raw,str) and ":" in raw:
            try:
                mm,ss=raw.split(":",1)
                metrics[name]=int(mm)+int(ss)/60
            except ValueError:
                continue
        elif "/" in name:
            sides=str(raw).split("-")
            if len(sides)!=2:
                continue
            a,b=_float(sides[0]),_float(sides[1])
            if a is not None and b is not None:
                left,right=name.split("/")
                metrics[left]=a
                metrics[right]=b
        else:
            val=_float(raw)
            if val is not None:
                metrics[name]=val
    return metrics


def _regular_season_games(payload, season, today=None):
    today=today or datetime.now(timezone.utc).date()
    first=date(season-1,10,1)
    events=payload.get("events") or {}
    labels=payload.get("labels") or []
    out={}
    for group in payload.get("seasonTypes") or []:
        if "regular" not in str(group.get("displayName","")).lower():
            continue
        for category in group.get("categories") or []:
            for row in category.get("events") or []:
                event_id=str(row.get("eventId",""))
                event=events.get(event_id,{}) if isinstance(events,dict) else {}
                event=event or {}
                game_day=_date(event.get("gameDate") or event.get("date"))
                if game_day is None or not (first <= game_day <= today):
                    continue
                stats=_parse_row(labels,row.get("stats") or [])
                if stats.get("MIN",0)<=0:
                    continue
                if not REQUIRED.issubset(stats):
                    continue
                # Date and game ID keys exclude duplicate categories.
                out[event_id]=(game_day,stats)
    return [stats for _,stats in sorted(out.values(),key=lambda v:v[0])]


def score_stats(stats, scoring_items):
    weights={int(s["statId"]):float(s["points"]) for s in scoring_items
             if isinstance(s,dict) and "statId" in s and "points" in s}
    missing=[k for k in weights if k not in STAT_TO_FIELD or STAT_TO_FIELD[k] not in stats]
    if missing:
        return None,missing
    return round(sum(stats[STAT_TO_FIELD[k]]*v for k,v in weights.items()),2),[]


def actual_production(payload, scoring_items, season, today=None):
    if not isinstance(payload,dict):
        return {"status":"invalid_response"}
    if not isinstance(payload.get("seasonTypes"),list):
        return {"status":"game_log_structure_unrecognized"}
    if not isinstance(scoring_items,list) or not scoring_items:
        return {"status":"missing_league_scoring"}
    games=_regular_season_games(payload,season,today)
    if not games:
        return {"status":"no_verified_current_season_games"}
    scored=[]
    for row in games:
        value,missing=score_stats(row,scoring_items)
        if missing:
            return {"status":"missing_stat_columns","missing_stat_ids":sorted(set(missing))}
        scored.append((value,row["MIN"]))
    values=[v for v,_ in scored]
    mins=[m for _,m in scored]
    recent=values[-5:]
    previous=values[-10:-5]
    return {
        "status":"ok",
        "fantasy_total":round(sum(values),2),
        "fantasy_avg":round(sum(values)/len(values),2),
        "avg_minutes":round(sum(mins)/len(mins),2),
        "last_five_fantasy_avg":round(sum(recent)/len(recent),2) if len(recent)>=3 else None,
        "prior_five_fantasy_avg":round(sum(previous)/len(previous),2) if len(previous)>=3 else None,
        "recent_trend_delta":round(sum(recent)/len(recent)-sum(previous)/len(previous),2)
            if len(recent)>=3 and len(previous)>=3 else None,
        "last_five_game_points":[round(v,2) for v in recent],
        "games_played_verified":len(values),
        "source":"ESPN NBA dated regular-season game logs, scored using ESPN fantasy league settings",
        "coverage":"dated_current_season_game_logs",
    }
