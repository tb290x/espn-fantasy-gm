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
