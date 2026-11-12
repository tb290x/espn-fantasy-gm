"""Read-only ESPN Fantasy Basketball roster sync; requires no account-changing permissions."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
BASE = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{season}/segments/0/leagues/{league_id}"
VIEWS = ("mTeam", "mRoster", "mSettings", "mMatchupScore")


def fetch(session, league):
    url = BASE.format(**league)
    cookies = {}
    if os.getenv("ESPN_S2") and os.getenv("ESPN_SWID"):
        cookies = {"espn_s2": os.environ["ESPN_S2"], "SWID": os.environ["ESPN_SWID"]}
    for attempt in range(3):
        try:
            response = session.get(url, params=[("view", view) for view in VIEWS],
                                   cookies=cookies, timeout=25)
            if response.status_code in (401, 403):
                return None, "private_or_forbidden"
            if response.status_code == 404:
                return None, "not_found_or_season_unavailable"
            response.raise_for_status()
            data = response.json()
            if any(item.get("type") == "AUTH_LEAGUE_NOT_VISIBLE" for item in data.get("details", [])):
                return None, "private_or_forbidden"
            if not isinstance(data.get("teams"), list):
                return None, "unexpected_response_no_teams"
            return data, "ok"
        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                return None, "request_failed_" + type(exc).__name__
            time.sleep(2 ** attempt)
    return None, "unknown"


def summarize(data, league):
    target = next((team for team in data["teams"] if team.get("id") == league["team_id"]), None)
    if target is None:
        return {"status": "team_id_not_found", "available_team_ids": [t.get("id") for t in data["teams"]]}
    players = []
    for entry in target.get("roster", {}).get("entries", []):
        player = entry.get("playerPoolEntry", {}).get("player", {})
        players.append({
            "player_id": player.get("id"),
            "name": player.get("fullName"),
            "pro_team_id": player.get("proTeamId"),
            "injury_status": player.get("injuryStatus"),
            "lineup_slot_id": entry.get("lineupSlotId"),
            "eligible_slot_ids": player.get("eligibleSlots", []),
        })
    settings = data.get("settings", {})
    return {
        "status": "ok",
        "team_name": " ".join(filter(None, [target.get("location"), target.get("nickname")])).strip() or target.get("name"),
        "roster": players,
        "roster_count": len(players),
        "league_name": settings.get("name"),
        "scoring_settings": settings.get("scoringSettings", {}),
        "roster_settings": settings.get("rosterSettings", {}),
        "record": target.get("record", {}),
        "scoring_period": data.get("scoringPeriodId"),
        "matchup_period": data.get("status", {}).get("currentMatchupPeriod"),
    }


def main():
    leagues = json.loads((ROOT / "leagues.json").read_text(encoding="utf-8"))
    report = {"synced_at_utc": datetime.now(timezone.utc).isoformat(), "season": 2027, "leagues": []}
    with requests.Session() as session:
        session.headers.update({"Accept": "application/json", "User-Agent": "FantasyRosterMonitor/1.0"})
        for league in leagues:
            data, status = fetch(session, league)
            item = {**league, **(summarize(data, league) if data is not None else {"status": status})}
            report["leagues"].append(item)
            print(f"{league['label']} ({league['league_id']}): {item['status']}" +
                  (f" | {item.get('team_name', '')} | {item.get('roster_count', 0)} players" if item['status'] == "ok" else ""))
            time.sleep(1.5)
    OUT.mkdir(exist_ok=True)
    output = OUT / "fantasy_snapshot.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Snapshot: {output}")
    return 0 if all(item["status"] == "ok" for item in report["leagues"]) else 1


if __name__ == "__main__":
    sys.exit(main())
