**Fantasy GM decision rules:** Read [FANTASY_GM_POLICY.md](FANTASY_GM_POLICY.md) before giving any add/drop recommendation. Full-week scheduled and eligible scoring appearances come first, followed by current fantasy average, current total, average minutes, and recent hot streak. No forced transactions.

# ESPN Fantasy GM

Read-only roster synchronization for four ESPN Fantasy Basketball leagues (2026–27 season). Uses ESPN's unofficial read API and publishes the latest snapshot as `latest_snapshot.json` in this private repository and also stores short-lived GitHub Actions artifacts. No player transactions are performed.

## Setup

1. Keep this repository **private**.
2. Revoke the ESPN session previously exposed in chat and sign in again to obtain fresh cookies.
3. Go to **Settings → Secrets and variables → Actions**, and create repository secrets named `ESPN_S2` and `ESPN_SWID`. Include the braces in the SWID value. Never commit or share the values.
4. Open **Actions → ESPN Fantasy GM — Roster Sync → Run workflow**.
5. Check that all four league results say `ok`, then confirm `latest_snapshot.json` appears at the repository root. ChatGPT can fetch that file from the connected GitHub account whenever asked to analyze your teams.

Scheduled checks: 8:07 AM, 12:07 PM, 5:07 PM, and 10:07 PM America/Chicago. GitHub scheduled runs can be delayed.

## Local test

```powershell
py -m pip install -r requirements.txt
$env:ESPN_S2 = Read-Host 'ESPN S2'
$env:ESPN_SWID = Read-Host 'ESPN SWID'
py sync.py
```

Treat ESPN session cookies as passwords. Avoid exposing them in PowerShell command history and screenshot captures.

**Scope:** Data sync only. ChatGPT can read the latest snapshot on demand using its connected GitHub tools, but does not automatically load it in every conversation or send unsolicited alerts. This does not yet fetch waiver-wire rankings or NBA injury updates. Snapshots in this private repository may be visible to collaborators and remain in git history.

## Expanded data (waivers + matchups)

The snapshot now also contains, for each league:
- `free_agents.players`: up to 100 sampled ESPN available players with injury and ownership metadata; may include free agents and waiver-status players, not necessarily immediately claimable.
- `current_matchup`: current opponent, each side's ESPN score, live projection when populated, and opponent roster.

Free agents are queried separately per league; never assume a player available in one league is available in another. A successful workflow requires all four leagues to return valid free-agent and matchup data, and on partial failure the previous published snapshot is retained. On a failed run, check the **Sync all four leagues** log for `free_agents` or `matchup` statuses. This code uses an unofficial ESPN interface and requires validation on a live workflow run.

To verify: Actions → ESPN Fantasy GM - Roster Sync → Run workflow; then inspect `latest_snapshot.json` and the newest run logs. No new secrets are required.

## Performance and week-planning feeds (November 2026 upgrade)

Additional read-only module: [analytics.py](analytics.py). Automated regression tests: [tests/test_analytics.py](tests/test_analytics.py).

**Input feeds:** ESPN fantasy mRoster actual-season stats and daily stat entries, ESPN league-weighted `appliedAverage`/`appliedTotal`, NBA minutes (stat 40) where available, ESPN free-agent player statistics, league acquisition settings, ESPN `scheduleSettings.matchupPeriods` for the exact matchup-week dates, ESPN season `proTeamSchedules_wl` for fantasy pro-team IDs, and ESPN public NBA scoreboard for daily games. There are no new secrets or subscriptions.

**New output fields:**
- Each roster and candidate's `production`: season fantasy average, actual season total, average minutes, last five game average and trend, with source/coverage flags.
- `week_analysis.days`: both teams' scheduled rostered games and **maximum position-eligible potential scoring appearances**, by remaining day.
- `week_analysis.full_matchup_dates` and `past_days_current_roster_schedule_only`: whole-week calendar with past dates clearly marked as schedule based on *current* roster, not a reconstruction of historic starts.
- `week_analysis.add_drop_schedule_scenarios`: per-day and remainder-of-week player-game changes for up to 35 immediate FREEAGENT candidates against every potential dropped player. These are **not** transaction orders or rankings by production.
- `data_quality`: count of roster players with verified averages, totals, minutes and recent-game samples. `recommendation_ready` is false unless complete roster coverage and the week feed are present.

**Important limitations:** The ESPN fantasy API is unofficial. Future starts, DNPs, game-time injuries, acquisitions, lineup locks, historical roster changes, and actual weekly transactions cannot be inferred from a current roster alone. Not all ESPN player records contain enough verified game logs to calculate recent trends or minutes; missing values remain null. Daily maximum eligible counts are an optimistic lineup-capacity scenario, not confirmed starts or a win forecast. The waiver list is the top 100 sample, not every available player. Matchup live final projections can still be null.

**Validate the upgrade:**
1. Open the **Fantasy GM - Offline Tests** workflow; check that unit tests pass.
2. Manually trigger **ESPN Fantasy GM - Roster Sync** to run the network requests. A previous snapshot stays available if the core sync fails.
3. Open the **Sync all four leagues** logs: confirm per-league `week=ok` and `performance_coverage`; inspect `data_quality` and `sources.pro_team_mapping.mapped_team_count` in `latest_snapshot.json`. Do not claim complete coverage merely because the overall workflow succeeded.

### NBA minutes fallback

[nba_context.py](nba_context.py) requests ESPN public NBA athlete game logs for missing average minutes and a recent five-game minute trend. Requests are de-duplicated by player ID, rate-limited to approximately one per second, and capped at 95 per sync (all rostered players first, then first 12 free agents in each league). Incomplete API coverage is flagged and not fabricated. This feed never replaces ESPN league-specific fantasy points.

All calculations are read-only. Use the manual workflow run to confirm the new data_quality fields before acting on recommendations.
