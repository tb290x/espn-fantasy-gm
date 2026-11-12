"""Offline fixture tests for ESPN NBA minutes feed."""
import unittest
from nba_context import parse_gamelog

class TestNbaMinutes(unittest.TestCase):
    def test_parses_regular_season_only(self):
        payload = {
            "labels":["MIN","PTS"],
            "events":{
                "a":{"gameDate":"2026-10-25T00:00Z"},
                "b":{"gameDate":"2026-10-26T00:00Z"},
                "c":{"gameDate":"2026-10-27T00:00Z"},
                "x":{"gameDate":"2026-05-01T00:00Z"},
            },
            "seasonTypes":[
                {"displayName":"2026-27 Regular Season","categories":[{"events":[
                    {"eventId":"a","stats":["30","20"]},
                    {"eventId":"b","stats":["32:30","25"]},
                    {"eventId":"c","stats":["27","12"]},
                ]}]},
                {"displayName":"Preseason","categories":[{"events":[
                    {"eventId":"x","stats":["40","20"]},
                ]}]},
            ]
        }
        data=parse_gamelog(payload)
        self.assertEqual(data["status"],"ok")
        self.assertEqual(data["games_with_minutes"],3)
        self.assertAlmostEqual(data["avg_minutes"],29.83,places=2)
        self.assertEqual(len(data["last_five_minutes"]),3)

    def test_rejects_missing_minutes(self):
        self.assertEqual(parse_gamelog({"labels":["PTS"]})["status"],"minutes_column_missing")

if __name__ == "__main__":
    unittest.main()
