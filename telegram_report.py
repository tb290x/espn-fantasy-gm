"""Read-only Fantasy GM Telegram report generator.

Uses current/previous ESPN snapshots, never calls ESPN transactions.
Does not equate a scheduled NBA game with a guaranteed lineup start.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from analytics import daily_capacity, _slots

TZ = ZoneInfo("America/Chicago")
ROOT = Path(__file__).resolve().parent
BAD_INJURIES = {"OUT", "INJURY_RESERVE", "DOUBTFUL", "SUSPENDED"}
SLOTS = {0:"PG",1:"SG",2:"SF",3:"PF",4:"C",5:"G",6:"F",11:"UTIL"}
SHORT_DAYS = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def time_of(data):
    try:
        return datetime.fromisoformat(data["synced_at_utc"].replace("Z","+00:00"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def fmt(value, digits=1):
    return "—" if value is None else f"{value:.{digits}f}"


def score(league):
    match = league.get("current_matchup") or {}
    my = ((match.get("my_score") or {}).get("total_points"))
    opp = ((match.get("opponent_score") or {}).get("total_points"))
    if not isinstance(my, (float,int)) or not isinstance(opp, (float,int)):
        return "score unavailable", None
    delta = my-opp
    return f"{my:g}–{opp:g} ({delta:+g})",delta


def comparison(previous, league):
    if not previous:
        return "Prior snapshot unavailable; overnight changes cannot be verified."
    old = next((x for x in previous.get("leagues", []) if x.get("league_id")==league.get("league_id")),None)
    if not old:
        return "No matching prior league snapshot."
    prior_time=time_of(previous)
    current_time=None
    now_score,now_delta=score(league)
    prev_score,prev_delta=score(old)
    if now_delta is None or prev_delta is None:
        return "Score delta unavailable."
    a=(league.get("current_matchup") or {})
    b=(old.get("current_matchup") or {})
    ma=(a.get("my_score") or {}).get("total_points")
    mb=(b.get("my_score") or {}).get("total_points")
    oa=(a.get("opponent_score") or {}).get("total_points")
    ob=(b.get("opponent_score") or {}).get("total_points")
    if ma is None or mb is None or oa is None or ob is None:
        return "Score delta unavailable."
    label = prior_time.astimezone(TZ).strftime("%b %d %I:%M %p") if prior_time else "last sync"
    return f"Since {label}: you {ma-mb:+g}, opponent {oa-ob:+g}; margin {now_delta-prev_delta:+g}."


def performance(p):
    v=p.get("production") or {}
    required=("fantasy_avg","fantasy_total","avg_minutes","last_five_fantasy_avg")
    if v.get("coverage")!="dated_current_season_game_logs" or any(v.get(k) is None for k in required):
        return None
    return v


def best_candidate(league, nba_days, mapping, today):
    """Conservatively identify only verified season-long upgrades with no
    loss of position-eligible remaining player-games.

    Counts are upper bounds, based on current injury/status and eligible slots.
    Don't advise an immediate add if it would use a full IR slot or make an
    illegal starting configuration.
    """
    week=league.get("week_analysis") or {}
    if week.get("status")!="ok" or not mapping or not nba_days:
        return None
    dates=[x["date"] for x in week.get("days",[]) if x.get("date") in nba_days]
    if not dates:
        return None
    roster=league.get("roster") or []
    settings=league.get("roster_settings") or {}
    usable_slots=set(_slots(settings))
    if not usable_slots:
        return None
    baseline=daily_capacity(roster,settings,dates,nba_days,mapping)
    advantage=week.get("remaining_max_eligible_advantage",0)
    _,margin=score(league)
    leading=margin is not None and margin>=0
    choices=[]
    for add in (league.get("free_agents") or {}).get("players",[]):
        ap=performance(add)
        if (not ap or add.get("availability_status")!="FREEAGENT"
            or add.get("injury_status") in BAD_INJURIES
            or not (usable_slots & set(add.get("eligible_slot_ids") or []))):
            continue
        for drop in roster:
            dp=performance(drop)
            if dp is None or drop.get("lineup_slot_id") in (13,14,15):
                continue
            if not add.get("player_id") or not drop.get("player_id") or add.get("player_id")==drop.get("player_id"):
                continue
            # Require a genuine average upgrade, rather than a speculative
            # single-game stream. Holding a lead raises the required gain.
            upgrade=ap["fantasy_avg"]-dp["fantasy_avg"]
            if upgrade < (5 if leading else 3):
                continue
            if ap["avg_minutes"]+2 < dp["avg_minutes"] or ap["last_five_fantasy_avg"]+3 < dp["last_five_fantasy_avg"]:
                continue
            after=[p for p in roster if p.get("player_id")!=drop.get("player_id")]+[add]
            changed=daily_capacity(after,settings,dates,nba_days,mapping)
            d=[x["max_eligible_scoring_appearances"]-y["max_eligible_scoring_appearances"] for x,y in zip(changed["days"],baseline["days"])]
            net=sum(d)
            if net<0:
                continue
            # Player can contribute only if the additional roster preserves
            # a legal lineup; no automatic PG-for-C substitution.
            # Today is important; do not sell a move as tonight's pickup
            # when the candidate has no game today.
            today_game=mapping.get(add.get("pro_team_id")) in nba_days.get(today,[])
            ranks=(upgrade, ap["fantasy_total"]-dp["fantasy_total"],
                   ap["avg_minutes"]-dp["avg_minutes"],
                   ap["last_five_fantasy_avg"]-dp["last_five_fantasy_avg"])
            benefit=net*20 + upgrade*min(3,sum(mapping.get(add.get("pro_team_id")) in nba_days.get(day,[]) for day in dates))
            choices.append((benefit,net,today_game,ranks,add,drop,d,dates))
    if not choices:
        return None
    choices.sort(key=lambda x:(x[0],x[1],x[2],x[3]),reverse=True)
    _,net,today_game,ranks,add,drop,d,dates=choices[0]
    return {
        "add":add,"drop":drop,"net":net,"today_game":today_game,"days":dates,
        "deltas":d,"ranks":ranks,
        "note":"Preliminary candidate, not a validated transaction. Recheck live injury, claim availability, add limit and lineup locks.",
    }


def lineup_risks(league,day,nba_days,mapping):
    candidates=[]
    for p in league.get("roster",[]):
        team=mapping.get(p.get("pro_team_id"))
        if team not in nba_days.get(day,[]):
            continue
        injury=p.get("injury_status") or ""
        slot=p.get("lineup_slot_id")
        if injury in BAD_INJURIES and slot not in (12,13,14,15):
            candidates.append(f"{p.get('name')}: {injury} in active slot")
        elif injury in {"DAY_TO_DAY","QUESTIONABLE"}:
            candidates.append(f"{p.get('name')}: {injury} — recheck")
    return candidates[:2]


def report(data,previous,mode,now=None):
    now=now or datetime.now(timezone.utc)
    stamp=time_of(data)
    local=now.astimezone(TZ)
    if not stamp:
        return "⚠️ Fantasy GM: no valid ESPN snapshot timestamp. No player advice generated."
    age=(now-stamp).total_seconds()/60
    if age>95 or age< -10:
        return (f"⚠️ Fantasy GM {mode.upper()}: data is stale or clock is inconsistent. "
                f"Last snapshot {stamp.astimezone(TZ).strftime('%b %d %I:%M %p')}. "
                "No add/drop advice sent; check GitHub Actions.")
    heads={"morning":"🌅 FANTASY GM — MORNING RECAP",
           "midday":"🏀 FANTASY GM — MIDDAY STRATEGY",
           "pregame":"🚨 FANTASY GM — PREGAME CHECK"}
    chunks=[heads[mode],
            f"{local.strftime('%a %b %d, %I:%M %p')} CT | ESPN sync {stamp.astimezone(TZ).strftime('%I:%M %p')}"]
    nba=(data.get("nba_schedule") or {}).get("days") or {}
    mapping={int(k):v for k,v in ((data.get("sources") or {}).get("pro_team_abbreviations") or {}).items()}
    today=local.date().isoformat()
    previous_time=time_of(previous) if previous else None
    for league in data.get("leagues",[]):
        title=league.get("league_name") or league.get("label") or "Unknown league"
        team=league.get("team_name") or ""
        chunks.append(f"\n━━━━━━━━━━━━\n{title}\n{team}")
        if league.get("status")!="ok":
            chunks.append("⚠️ League sync unavailable; no advice.")
            continue
        curr,margin=score(league)
        chunks.append(f"Score: {curr}")
        week=league.get("week_analysis") or {}
        if week.get("status")=="ok":
            total_my=week.get("my_remaining_max_eligible")
            total_opp=week.get("opponent_remaining_max_eligible")
            chunks.append(f"Remaining eligible appearances: {total_my} vs {total_opp}")
            days=week.get("days") or []
            chunks.append("Daily: "+ " | ".join(
                f"{SHORT_DAYS[datetime.fromisoformat(d['date']).weekday()]} {d['my_max_eligible']}–{d['opponent_max_eligible']}"
                for d in days if d.get("date", "")>=today
            ))
        else:
            chunks.append("⚠️ Remaining-week schedule unverified.")
        if mode=="morning":
            chunks.append(comparison(previous,league))
            continue
        if mode=="pregame":
            if previous and previous_time and previous_time.astimezone(TZ).date()==local.date():
                chunks.append(comparison(previous,league))
            else:
                chunks.append("No same-day baseline to verify changes since noon.")
        for issue in lineup_risks(league,today,nba,mapping):
            chunks.append("⚠️ "+issue)
        candidate=best_candidate(league,nba,mapping,today)
        if candidate:
            add,drop=candidate["add"],candidate["drop"]
            ap,dp=performance(add),performance(drop)
            changes=" ".join(f"{SHORT_DAYS[datetime.fromisoformat(day).weekday()]}:{diff:+d}"
                             for day,diff in zip(candidate["days"],candidate["deltas"]))
            chunks.append(
                f"🔎 WATCH: {add['name']} ↔ {drop['name']} "
                f"(FA, {'plays today' if candidate['today_game'] else 'off today'}; "
                f"week {candidate['net']:+d} starts).")
            chunks.append(f"FPPG {fmt(ap['fantasy_avg'])}/{fmt(dp['fantasy_avg'])}, "
                          f"total {ap['fantasy_total']:g}/{dp['fantasy_total']:g}, "
                          f"MIN {fmt(ap['avg_minutes'])}/{fmt(dp['avg_minutes'])}, "
                          f"L5 {fmt(ap['last_five_fantasy_avg'])}/{fmt(dp['last_five_fantasy_avg'])}.")
            chunks.append(f"Daily change: {changes}. VERIFY injury, lock and transaction rights.")
        else:
            chunks.append("✅ NO MOVE from verified candidates. Protect the whole week.")
    chunks.append("\nNote: weekly counts are maximum position-eligible opportunities, NOT guaranteed starts. "
                  "No automatic fantasy roster changes. Injury news and free-agent status can change.")
    # Keep one Telegram message per report within Telegram's 4096-char limit.
    msg="\n".join(chunks)
    if len(msg)>3950:
        # Prefer losing verbose WATCH lines over hiding a league or truncated decision.
        compact=[line for line in chunks if not line.startswith("FPPG ") and not line.startswith("Daily change:")]
        msg="\n".join(compact)
    if len(msg)>3950:
        msg=msg[:3900]+"\n… Full details available in ChatGPT."
    return msg


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=["morning","midday","pregame"],required=True)
    parser.add_argument("--latest",default=str(ROOT/"latest_snapshot.json"))
    parser.add_argument("--previous",default=str(ROOT/"previous_snapshot.json"))
    parser.add_argument("--output",default="output/telegram_report.txt")
    args=parser.parse_args()
    content=report(load(args.latest) or {},load(args.previous),args.mode)
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content,encoding="utf-8")
    print(f"Generated {args.mode} Telegram report ({len(content)} characters). No secrets printed.")


if __name__=="__main__":
    main()
