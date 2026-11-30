# Narrative contract

The draft is ordinary Markdown with two kinds of markers. `python scripts/analyze.py render
analysis.json draft.md` lints it, fills the markers and adds numbered notes and a receipt.

## Placeholders

| Placeholder | Renders as |
|---|---|
| `{fg3_pct}` or `{fg3_pct.value}` | the metric's value, formatted (`40.0 %`) |
| `{fg3_pct.lo}`, `{fg3_pct.hi}` | the ends of its 80 % interval |
| `{fg3_pct.interval}` | the interval as a range (`17.5–67.3 %`) |
| `{fg3_pct.level}` | the interval's level (`80 %`) |
| `{fg3_pct.rest}` | the same metric for the rest of the team |
| `{fg3_pct.prob}` | the probability that the true value is above the rest of the team |
| `{fg3_pct.wep}` | that probability in words (`likely`) |
| `{fg3_pct.wep_below}` | the probability of being below, in words |
| `{fg3_pct.more}` | attempts at the current rate before it is and stays likely |
| `{fg3_pct.games}` | the games the value is pooled over |
| `{player.pts}`, `{team.fga}`, `{rest.fg3a}`, `{opponent.tov}`, `{player.min}`, `{player.games}` | pooled totals |
| `{input.player}`, `{input.league}`, `{input.games}` | the input |
| `{external.ortg}` | a rating the user supplied, echoed as given |

Any metric ID from `references/metrics.md` works. Intervals, `prob`, `wep` and `more` exist
only for the metrics that have them (shooting percentages, TS%, eFG%), and `rest` and the
comparisons only when team totals were given.

## Rule citations

Write `[F:rule_id]` where a rule supports a sentence. Each cited rule becomes a numbered note
with the computed reason and its sources. Cite only rules listed under `flags` in the
analysis, and cite every rule there whose severity is `high`.

## Lint

The draft is rejected, with line and column, for:

| Class | When |
|---|---|
| `digit` | a number typed into the narrative instead of a placeholder |
| `unknown_placeholder` | a placeholder that does not exist |
| `unavailable_metric` | a placeholder for a value the data cannot support (see `unavailable`) |
| `rule_not_fired` | a citation of a rule that did not fire |
| `missing_high_rule` | a high-severity rule fired and is not cited |
| `certainty_word` | a word of certainty (clearly, certain, elite, proves, definitely; selvästi, varma, kiistatta, eliitti) while `small_sample_rate` or `small_minutes_extrapolation` is active, or a placeholder of a flagged metric that would sound settled: a `.wep` saying "almost certain" or "almost certainly not", a `.prob` in those bands, or a `.more` of zero |

Digits that are not statistics are allowed: ISO dates (`2026-11-14`), jersey numbers (`#14`),
numbered list markers, the names of statistics and units (3P%, 2PA, 3-point, per 40), and
passages in quotes that the user wrote in the take.

## Example

```
**Bottom line:** {input.player} made {player.fg3m} of {player.fg3a} threes. That is
{fg3_pct} with a {fg3_pct.level} interval of {fg3_pct.interval}, far too few attempts to call
him a shooter either way [F:small_sample_rate].

It is {fg3_pct.wep} that his true rate is above his teammates' {fg3_pct.rest}; at his
current rate it would take about {fg3_pct.more} more attempts before that is likely.
```
