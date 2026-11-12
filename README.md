# ESPN Fantasy GM

Read-only roster synchronization for four ESPN Fantasy Basketball leagues (2026–27 season). Uses ESPN's unofficial read API and stores snapshots as short-lived GitHub Actions artifacts. No player transactions are performed.

## Setup

1. Keep this repository **private**.
2. Revoke the ESPN session previously exposed in chat and sign in again to obtain fresh cookies.
3. Go to **Settings → Secrets and variables → Actions**, and create repository secrets named `ESPN_S2` and `ESPN_SWID`. Include the braces in the SWID value. Never commit or share the values.
4. Open **Actions → ESPN Fantasy GM — Roster Sync → Run workflow**.
5. Check that all four league results say `ok`, then download the `espn-fantasy-snapshot` artifact from the run.

Scheduled checks: 8:07 AM, 12:07 PM, 5:07 PM, and 10:07 PM America/Chicago. GitHub scheduled runs can be delayed.

## Local test

```powershell
py -m pip install -r requirements.txt
$env:ESPN_S2 = Read-Host 'ESPN S2'
$env:ESPN_SWID = Read-Host 'ESPN SWID'
py sync.py
```

Treat ESPN session cookies as passwords. Avoid exposing them in PowerShell command history and screenshot captures.

**Scope:** Data sync only. This does not yet deliver ChatGPT notifications, fetch waiver-wire rankings or NBA injury updates, or update Google Sheets. Those are separate integrations.
