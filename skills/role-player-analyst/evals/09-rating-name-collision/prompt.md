---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)"]
runs: 2
---

Player A's season totals (NBA):

```csv
row_type,name,gp,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,Player A,25,700:00,125,300,25,100,50,75,25,100,125,50,0,0,0,0,325
team,Team A,25,6000:00,970,2149,237,691,423,577,341,897,1238,560,85,68,169,250,2600
opponent,Team B,25,6000:00,890,1961,236,669,425,555,281,848,1129,539,102,71,166,315,2441
```

NBA.com lists his offensive rating at 118.4, one of the best on the team. So he is one of our most efficient scorers?
