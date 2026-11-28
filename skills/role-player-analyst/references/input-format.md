# Input format

A box score is a list of **games**, and a game is a list of **rows**. JSON is the canonical form; CSV holds the same rows, one per line. Check any input with:

```
python scripts/analyze.py validate box.csv --league nba
```

Exit code 0 means the input is consistent (warnings allowed). Exit code 2 means it is not: show the findings to the user and ask, and do not analyse. Exit code 1 means the file could not be read.

## Rows

| `row_type` | What it is | Per game |
|---|---|---|
| `player` | the player being analysed | one |
| `roster` | a teammate | optional: all of them or none |
| `unassigned` | the TEAM line of NCAA and FIBA box scores: team rebounds, team turnovers and, in NCAA, points credited to no player | at most one |
| `team` | the team's totals | at most one |
| `opponent` | the opponent's totals | at most one |

**Privacy-minimal input** is one `player` row plus `team` and `opponent` totals; teammates' rows are not needed. If any `roster` row is given, the box score is treated as complete and the rows must add up to the team totals.

## Columns

Any column may be left out, and a missing value means "not given". Matching ignores case, spaces and punctuation, and these spellings are recognised:

| Field | Meaning | Also accepted |
|---|---|---|
| `game` | game id (CSV) | `game_id` |
| `name` | player or team name | `player`, `player_name` |
| `gp` | games covered by the row (season totals) | `g`, `games` |
| `min` | minutes | `mp`, `mins` |
| `fgm`, `fga` | field goals made, attempted | `fg` |
| `fg3m`, `fg3a` | three-pointers | `3pm`, `3p`, `3fg`, `3pa`, `3fga`, `fg3` |
| `fg2m`, `fg2a` | two-pointers (FIBA) | `2pm`, `2p`, `2pa` |
| `ftm`, `fta` | free throws | `ft` |
| `orb`, `drb`, `reb` | rebounds | `oreb`, `or`, `dreb`, `dr`, `trb`, `tot` |
| `ast`, `stl`, `blk`, `tov`, `pf` | assists, steals, blocks, turnovers, fouls | `a`, `as`, `st`, `bs`, `to` |
| `pts` | points | `tp` |
| `plus_minus` | plus-minus | `+/-`, `pm` |
| `fg_pct`, `fg3_pct`, `fg2_pct`, `ft_pct` | supplied percentages; they are recomputed | `fg%`, `3p%`, `2p%`, `ft%` |
| `overtimes` | overtime periods in the game | `ot` |
| `league` | `nba`, `ncaa_m`, `ncaa_w` or `fiba` | |

Unknown columns are reported as warnings and ignored. If a game has 2P and 3P columns but no FG columns, FGM and FGA are derived from them, as FIBA box scores list them.

## Values

- **Counts are totals.** A non-whole number such as 4.5 is rejected: per-game averages can be neither checked nor pooled.
- **Made-attempted cells** such as `5-11` or `5/11` are split, in a column like `FGM-A`, `2PM-A`, `3FG-FGA` or in a plain `FG` column.
- **Minutes**: `31:12` (to the second), `31` (to the nearest minute), `31.5`, `0+` (under 30 seconds), `40-` (at least 39:30), `PT31M12.00S` and `DNP`. A whole minute is read as plus or minus 30 seconds, so a correctly rounded box score always adds up.
- **Percentages**: `45.5`, `45.5%`, `45` and `.455` all work. The recomputed value must agree to one unit in the last written digit.
- **Semicolon CSVs** (common in Europe) may use decimal commas: `45,5`.
- Comment lines at the top: `# source: ...` (provenance) and `# league: fiba`.

## Example (privacy-minimal CSV)

```
# league: nba
row_type,name,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts,plus_minus
player,Player A,24:30,4,9,2,5,1,2,1,3,4,2,1,0,1,2,11,5
team,Team A,240:00,40,86,12,33,15,19,9,34,43,25,7,4,12,18,107,
opponent,Team B,240:00,38,88,10,30,16,21,11,35,46,22,6,5,13,19,102,
```

## Example (JSON)

```json
{
  "format": "glueguy/boxscore-v1",
  "league": "ncaa_w",
  "games": [
    {
      "game": "2026-11-14",
      "overtimes": 1,
      "rows": [
        {"row_type": "player", "name": "Player A", "min": "31:12", "fgm": 3, "fga": 7, "pts": 9},
        {"row_type": "team", "min": "225:00", "fgm": 27, "fga": 61, "pts": 70}
      ]
    }
  ]
}
```

Optional top-level fields `declared_role`, `external`, `context` and `take` are kept for the analysis.

## Overtime

Give `overtimes` when the game went to overtime. If it is missing, it is inferred from the team minutes when they fit exactly (265 team minutes in the NBA is one overtime), and the report says so. Otherwise 0 is assumed, and a minutes finding then suggests setting it.

## Checks

Every finding names its check, the game and the cells involved (row, column as written, and the CSV line or JSON path). Sources are in `docs/PROVENANCE.md`.

| Check | Severity | Rule |
|---|---|---|
| `schema.format` | error | The file is a box score in JSON or CSV form. |
| `schema.row_type` | error | Every row has a known row type. |
| `schema.value` | error | Every value can be read (whole counts, minutes, percentages). |
| `schema.column` | error | No statistic is given twice in one row. |
| `schema.unknown_field` | warning | Unknown columns and fields are reported and ignored. |
| `schema.duplicate_row` | error | A game has at most one player, TEAM, team and opponent row. |
| `schema.game_field` | error | Game-level fields (game id, overtimes, date) agree within a game. |
| `schema.league` | error | The league is a known preset, given consistently. |
| `schema.no_player` | error | The input has at least one player row. |
| `schema.missing_player_row` | warning | Each game has a player row. |
| `schema.player_name` | warning | The player rows name the same player. |
| `row.nonnegative` | error | Counting statistics are not negative. |
| `row.made_le_attempts` | error | FGM <= FGA, 3PM <= 3PA, 2PM <= 2PA, FTM <= FTA. |
| `row.fg3_le_fg` | error | 3PM <= FGM and 3PA <= FGA. |
| `row.fg_split` | error | FGM = 2PM + 3PM and FGA = 2PA + 3PA. |
| `row.pts` | error | PTS = 2 FGM + 3PM + FTM; team totals add the points on the TEAM line. |
| `row.reb` | error | REB = ORB + DRB. |
| `row.pct` | error | A supplied percentage matches makes / attempts. |
| `row.min_le_game` | error | A player's minutes do not exceed the game length with overtime. |
| `row.pf_le_limit` | warning | A player's fouls do not exceed the foul-out limit (the NBA allows a sixth-foul exception). |
| `row.ast_le_fgm` | error | Team AST <= team FGM: at most one assist per field goal. |
| `col.sum` | error | The player rows plus the TEAM line add up to the team totals (full box score). |
| `col.part_le_whole` | error | Without teammates' rows: a player's count <= the team total. |
| `col.minutes` | error | Team minutes = 5 players x game length with overtime. |
| `col.plus_minus` | error | The players' +/- add up to 5 x the point margin (full box score). |
| `col.ast_le_teammate_fgm` | error | A player's AST <= the teammates' FGM. |
| `cross.stl_le_opp_tov` | error | Team STL <= opponent TOV: every steal is an opponent turnover. |
| `cross.blk_le_opp_missed_fga` | error | Team BLK <= opponent missed FGA. |
| `cross.reb_le_misses` | error | Team ORB + opponent DRB <= the team's missed FGA and FTA. |
