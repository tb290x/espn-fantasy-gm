"""Offline tests for Telegram report safety and rendering."""
import unittest
from datetime import datetime,timezone
from telegram_report import report, best_candidate
from telegram_send import send_message

NOW=datetime(2026,11,12,17,0,tzinfo=timezone.utc)
TODAY="2026-11-12"

def fixture():
    from datetime import timedelta
    p=lambda name, pid, points, team, slot: {
        "name":name,"player_id":pid,"pro_team_id":team,"injury_status":"ACTIVE",
        "lineup_slot_id":slot,"eligible_slot_ids":[0,11,12],
        "production":{"coverage":"dated_current_season_game_logs",
                      "fantasy_avg":points,"fantasy_total":points*10,
                      "avg_minutes":30,"last_five_fantasy_avg":points}
    }
    roster=[p("Existing",1,20,1,0)]
    add=p("Better",2,31,2,12);add["availability_status"]="FREEAGENT"
    league={
        "league_id":17,"league_name":"Sample League","team_name":"Sample Team","status":"ok",
        "roster":roster,"free_agents":{"players":[add]},
        "current_matchup":{"my_score":{"total_points":50},"opponent_score":{"total_points":55}},
        "roster_settings":{"lineupSlotCounts":{"0":1,"11":1,"12":1}},
        "week_analysis":{"status":"ok","days":[{"date":TODAY,"my_max_eligible":1,"opponent_max_eligible":1}],
            "my_remaining_max_eligible":1,"opponent_remaining_max_eligible":1,"remaining_max_eligible_advantage":0}
    }
    return {
        "synced_at_utc":(NOW-timedelta(minutes=20)).isoformat(),
        "leagues":[league],
        "nba_schedule":{"status":"ok","days":{TODAY:["NYK","DET"]}},
        "sources":{"pro_team_abbreviations":{"1":"NYK","2":"DET"}}
    }

class TestReports(unittest.TestCase):
    def test_midday_report_includes_actual_name_and_four_factors(self):
        txt=report(fixture(),None,"midday",now=NOW)
        self.assertIn("Sample League",txt)
        self.assertIn("Better ↔ Existing",txt)
        self.assertIn("FPPG 31.0/20.0",txt)
        self.assertIn("Daily change",txt)
    def test_morning_does_not_invent_overnight_changes(self):
        txt=report(fixture(),None,"morning",now=NOW)
        self.assertIn("Prior snapshot unavailable",txt)
        self.assertNotIn("WATCH:",txt)
    def test_stale_data_prevents_advice(self):
        from datetime import timedelta
        txt=report(fixture(),None,"pregame",now=NOW+timedelta(hours=4))
        self.assertIn("stale",txt)
        self.assertNotIn("Better",txt)
    def test_missing_secrets_never_sent(self):
        with self.assertRaises(ValueError):
            send_message("test",None,None)
    def test_no_ineligible_center_replacement(self):
        data=fixture()
        league=data["leagues"][0]
        league["roster_settings"]["lineupSlotCounts"]={"4":1,"12":1}
        self.assertIsNone(best_candidate(league,data["nba_schedule"]["days"],{1:"NYK",2:"DET"},TODAY))

if __name__=="__main__":
    unittest.main()
