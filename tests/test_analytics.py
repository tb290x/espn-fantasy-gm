"""Synthetic offline regression tests: no ESPN credentials, no network."""
import unittest
from datetime import date
from analytics import player_production, matchup_dates, pro_team_abbr_map, daily_capacity, scenario_delta
from sync import reject_impossible_season_stats

class TestFantasyAnalytics(unittest.TestCase):
    def test_espn_stat_source_and_authoritative_average(self):
        player = {"stats":[
            {"statSourceId":0, "statSplitTypeId":0, "scoringPeriodId":0,
             "seasonId":2027, "appliedTotal":300, "appliedAverage":30,
             "stats":{"40":310}},
            {"statSourceId":1, "statSplitTypeId":0, "scoringPeriodId":0,
             "seasonId":2027, "appliedTotal":999, "appliedAverage":99},
            {"statSourceId":0, "statSplitTypeId":1, "scoringPeriodId":20,
             "seasonId":2027, "appliedTotal":31, "stats":{"40":32}},
            {"statSourceId":0, "statSplitTypeId":1, "scoringPeriodId":21,
             "seasonId":2027, "appliedTotal":28, "stats":{"40":30}},
            {"statSourceId":0, "statSplitTypeId":1, "scoringPeriodId":22,
             "seasonId":2027, "appliedTotal":36, "stats":{"40":35}},
        ]}
        s = player_production(player, season=2027)
        self.assertEqual(s["fantasy_total"], 300)
        self.assertEqual(s["fantasy_avg"], 30)
        self.assertEqual(s["games_played_inferred_from_average"], 10)
        self.assertEqual(s["avg_minutes"], 31)
        self.assertEqual(s["last_five_fantasy_avg"], round((31+28+36)/3,2))
        self.assertEqual(s["games_played_verified"], 3)

    def test_reject_impossible_midseason_totals(self):
        item={"scoring_period":24,"roster":[{"production":{
            "fantasy_total":3226,"fantasy_avg":50.41,
            "games_played_inferred_from_average":64,"avg_minutes":33.9
        }}],"free_agents":{"players":[]}}
        reject_impossible_season_stats(item)
        prod=item["roster"][0]["production"]
        self.assertIsNone(prod["fantasy_total"])
        self.assertIsNone(prod["fantasy_avg"])
        self.assertEqual(prod["coverage"],"rejected_inconsistent_season_game_count")

    def test_no_fabricated_average(self):
        s = player_production({"stats":[]})
        self.assertIsNone(s["fantasy_avg"])
        self.assertIsNone(s["avg_minutes"])

    def test_matchup_week_both_past_and_future(self):
        s = matchup_dates({"matchupPeriods":{"4":[4]},"matchupPeriodLength":1},4,23,date(2026,11,12))
        self.assertEqual(s["status"],"ok")
        self.assertEqual(s["dates"],["2026-11-12","2026-11-13","2026-11-14","2026-11-15"])
        self.assertEqual(s["full_matchup_dates"][0],"2026-11-09")

    def test_slot_matching_prevents_pg_at_center(self):
        settings = {"lineupSlotCounts":{"0":1,"4":1,"11":0,"12":2,"13":1}}
        games={"2026-11-12":["DET"]}
        teams={8:"DET"}
        players=[
            {"name":"A","pro_team_id":8,"injury_status":"ACTIVE","lineup_slot_id":0,"eligible_slot_ids":[0]},
            {"name":"B","pro_team_id":8,"injury_status":"ACTIVE","lineup_slot_id":12,"eligible_slot_ids":[0]},
        ]
        cap=daily_capacity(players,settings,["2026-11-12"],games,teams)
        self.assertEqual(cap["total_rostered_games"],2)
        self.assertEqual(cap["total_max_eligible_appearances"],1)

    def test_drop_may_lose_future_game(self):
        settings={"lineupSlotCounts":{"0":1,"11":1,"12":1}}
        days=["2026-11-12","2026-11-13"]
        sched={days[0]:["DET"],days[1]:["BOS"]}
        teams={8:"DET",2:"BOS"}
        roster=[{"player_id":1,"name":"Old","pro_team_id":2,"injury_status":"ACTIVE","lineup_slot_id":11,"eligible_slot_ids":[0,11]}]
        agents=[{"player_id":2,"name":"New","pro_team_id":8,"injury_status":"ACTIVE","availability_status":"FREEAGENT","eligible_slot_ids":[0,11]}]
        result=scenario_delta(roster,agents,settings,days,sched,teams)
        self.assertEqual(result["top_schedule_options"][0]["week_max_eligible_delta"],0)
        self.assertEqual(result["top_schedule_options"][0]["first_day_delta"],1)
        self.assertEqual(result["top_schedule_options"][0]["day_deltas"][1]["change"],-1)

    def test_map_based_on_espn_metadata_only(self):
        mapping=pro_team_abbr_map({"settings":{"proTeams":[{"id":4,"abbrev":"PHO"},{"id":7,"abbreviation":"GS"}]}})
        self.assertEqual(mapping,{4:"PHX",7:"GSW"})

if __name__ == "__main__":
    unittest.main()
