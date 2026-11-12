"""Regression checks: dated NBA game logs, correct league weights."""
import unittest
from datetime import date
from nba_production import actual_production, score_stats

def make_payload():
    labels=["MIN","FG","3PT","FT","REB","AST","BLK","STL","TO","PTS"]
    events={}
    rows=[]
    for i in range(1,7):
        event=str(i)
        events[event]={"gameDate":f"2026-11-{i+1:02d}T01:00:00Z"}
        rows.append({"eventId":event,"stats":["30","8-15","2-5","3-4","6","5","1","2","3","21"]})
    # A future game and a previous season must never count.
    events["future"]={"gameDate":"2027-04-01T01:00:00Z"}
    rows.append({"eventId":"future","stats":["40","20-20","10-10","10-10","20","20","10","10","0","60"]})
    events["old"]={"gameDate":"2025-12-01T01:00:00Z"}
    rows.append({"eventId":"old","stats":["40","20-20","10-10","10-10","20","20","10","10","0","60"]})
    return {"labels":labels,"events":events,"seasonTypes":[
        {"displayName":"Regular Season","categories":[{"events":rows}]}
    ]}

class TestActualNbaScoring(unittest.TestCase):
    def test_dated_games_and_specific_league_scoring(self):
        scoring=[
            {"statId":0,"points":1}, {"statId":1,"points":4},
            {"statId":2,"points":4},{"statId":3,"points":2},
            {"statId":6,"points":1},{"statId":11,"points":-2},
            {"statId":13,"points":2},{"statId":14,"points":-1},
            {"statId":15,"points":1},{"statId":16,"points":-1},
            {"statId":17,"points":1},
        ]
        out=actual_production(make_payload(),scoring,2027,date(2026,11,12))
        self.assertEqual(out["status"],"ok")
        self.assertEqual(out["games_played_verified"],6)
        # 21 + 4BLK + 8STL + 10AST + 6REB - 6TO
        # + 16FGM -15FGA +3FTM -4FTA +2(3PM) = 45
        self.assertEqual(out["fantasy_avg"],45)
        self.assertEqual(out["fantasy_total"],270)
        self.assertEqual(out["last_five_fantasy_avg"],45)
        self.assertEqual(out["avg_minutes"],30)

    def test_unknown_scoring_stat_cannot_be_guessed(self):
        value,missing=score_stats({"PTS":15},[{"statId":222,"points":1}])
        self.assertIsNone(value)
        self.assertEqual(missing,[222])

    def test_no_date_no_production(self):
        payload=make_payload()
        payload["events"]={}
        out=actual_production(payload,[{"statId":0,"points":1}],2027,date(2026,11,12))
        self.assertEqual(out["status"],"no_verified_current_season_games")

if __name__=="__main__":
    unittest.main()
