# Fantasy GM — Permanent Decision Policy

Read this policy before every analysis of any ESPN fantasy basketball league in this repository. This policy takes precedence over generic fantasy advice.

## League identity
Always use the real ESPN league name and user's actual team name, never 'League 1/2/3/4':
- ZA 2027 League — Belt To Ass — league 1099686663, team 1
- New Orleans Pro H2H Points League — tabias's Talented Team — league 1758959806, team 3
- Black Ops Hoops — TB's Terrifying Team — league 2116525890, team 10
- WarInThePaint — tabias's Talented Team — league 1574103914, team 5

Refresh names from ESPN if changed. Do not confuse identical team names across leagues.

## Priority order
**Availability and games that count across the ENTIRE CURRENT MATCHUP WEEK are the first gate.** A player who doesn't play that day creates no same-day points. Always evaluate the full week, not just the day of a prospective move.

Among viable choices, evaluate in this order:
1. Current average fantasy points per game (computed using the specific league's scoring rules, with explicit period and denominator).
2. Current fantasy points total (same season and scoring basis).
3. Current average minutes per game (and role/expected minutes for upcoming games).
4. Current hot streak / recent production (e.g., last 3/5/7 games; be explicit about sample, avoid overreaction).

Assess the **balance across all four**, not cherry-pick one metric. Consider injury status, confirmed participation and lineup locks as hard constraints. If data is missing or stale, do NOT make up averages, totals, minutes, projections or momentum.

## Weekly schedule and opponent comparison
For each league and **each remaining day of its ESPN matchup period**:
- Determine how many user's players and opponent's players have NBA games, and separately how many are *eligible to score* after injuries and daily lineup-slot capacity/locks. Raw scheduled roster games and projected active scoring appearances are different metrics; label them.
- Summarize full-week player-game counts for both teams, remaining counts, the daily gaps, and current fantasy score and remaining scoring opportunity.
- Measure what add/drop does to TODAY and EACH remaining day, and to the **full matchup week's total** (including schedule displacement and lost games from the drop).
- Model reasonable points if players perform near their **actual current per-game averages**; treat uncertain injuries and possible missed games as scenarios, not certainties.
- If ahead, avoid marginal pickups unless there is a sustainable upgrade or a material risk to weekly projected advantage.
- If behind and opponent has more remaining eligible players, explore pickups that narrow that shortfall while avoiding a worse weekly outcome.
- Consider weekly acquisition caps, waivers, add/drop timing and lineup locking before declaring a transaction executable.

## Positional and roster checks
- Confirm ESPN position eligibility for player acquired, lineup slot availability, the removed player's slot, active roster capacity and any IR constraints.
- Do not imply a PG can replace a dedicated C slot; valid UTIL movement or multi-player lineup rearrangement must be explicitly shown.
- Do not suggest off-day replacements as same-day improvements.
- Do not advise dropping an elite long-term player to stream a marginal matchup without a compelling, justified full-week and season-long case.

## Recommendation quality standard
- Check the exact league's real current waiver/free-agent status and transaction type (free agent vs waiver claim).
- Confirm today's NBA schedule and remaining matchup-week games and accurate injury/availability news.
- Check all four performance measures for BOTH incoming player and proposed drop.
- Compare the daily and full-week change in eligible scoring appearances and expected fantasy points.
- List specific add, drop, eligible starting placement, acquisition timing, weekly net games, and risks.
- Output 'NO MOVE' whenever no candidate clears the threshold; do NOT force three recommendations.
- Explicitly flag unverified or missing data. No fabricated production figures, current projections or win probabilities.
- Recommendations are advice only: never execute roster transactions without explicit user authorization and supported tools.

## Data requirements / implementation gap
The snapshot currently contains basic rosters, injury status, available-player lists (a capped sample), and matchup scores/opponent rosters. It **does not yet provide trustworthy league-specific current average FPPG, full season fantasy points, average NBA minutes, recent-game production or complete day-by-day remaining matchup-week scoring availability**. Until those are added and validated, report the limitation and restrict add/drop certainty appropriately. Extend API extraction or use credible corroborating data without inventing statistics.
