# glueguy

**A role-aware basketball stats analyst for Claude, built so you can verify it.**
The library computes every number. Claude only interprets. The design goal: the final text cannot contain a number the library did not compute.

> **Building in public.** Phases 1–3 of 8 are done; phase 4 (rules and roles) awaits review and phase 5 (the skill itself) is being tested. A preview can be installed (below). The plan is in [docs/ROADMAP.md](docs/ROADMAP.md).

## Why

Box scores, and the composite ratings built on them (PER, Game Score, EFF/PIR), systematically misjudge role players, the "glue guys":

- volume gets rewarded, so low-usage players look worse than they are;
- low usage inflates offensive rating;
- steals and blocks count events, not positioning, rotations or deterrence;
- small samples get read as if they were certain.

Language models repeat the same mistakes, and they also make numbers up.

## The idea (v0.1)

| | What it does |
|---|---|
| **Numbers from code** | Claude writes the narrative with placeholders such as `{fg3_pct}` and `{fg3_pct.lo}`. A renderer fills them from the library's output, and a linter rejects any digit the model typed. A wrong number cannot be written in the first place. |
| **Honest uncertainty** | Every rate comes with an interval and a probability. The wording ("likely", "almost certain") is computed from them, in both directions: no overclaiming on 5-of-6, no hedging on 160-of-180. |
| **Take checker** | Paste a claim ("bad defender, 2 steals all month") together with the data. You get a verdict (supported · not supported · can't tell from a box score · misleading frame) and a list of what to check on film. |
| **Evals** | Trap cases where plain models typically misread the stats, run with and without the skill. Results will be reported as they come out, weak spots included. |

Basketball is the demo. The pattern is meant to transfer to any domain where an AI analyst must not make things up:
- a deterministic core,
- data-driven rules,
- a parameterized narrative,
- computed confidence language,
- trap-case evals.

## Planned shape

```
box score (CSV / JSON / pasted table / screenshot)
  → validate   accounting identities; inconsistent input stops here
  → analyze    metrics + intervals + role signals + flags → analysis.json
  → Claude drafts the analysis with placeholders
  → render     fills in numbers, footnotes and a receipt, and lints the draft
```

The runtime is the Python standard library only, so the same code runs in Claude Code, claude.ai (as an uploaded skill), the Claude API's code-execution container and the browser (Pyodide).

## Install (preview)

In Claude Code:

```
/plugin marketplace add oliverk2004/glueguy
/plugin install glueguy@glueguy
```

For claude.ai, build the skill zip with `python tools/build_skill_zip.py` and upload `dist/role-player-analyst.zip` as a custom skill. The scripts use only the Python standard library.

## Project docs

- [Roadmap](docs/ROADMAP.md)
- [Specification](docs/SPEC.md)
- [Decisions](docs/DECISIONS.md)
- [Provenance and data policy](docs/PROVENANCE.md)

## License

MIT. Not affiliated with or endorsed by the NBA, the NCAA, FIBA, or any team or league.
