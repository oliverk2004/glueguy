---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)"]
runs: 2
---

Player A's season totals (NBA):

```csv
row_type,name,gp,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,Player A,30,900:00,90,210,30,90,160,180,0,90,90,60,0,0,0,0,370
team,Team A,30,7200:00,1151,2487,287,799,601,793,338,1085,1423,686,88,100,173,360,3190
opponent,Team B,30,7200:00,1094,2397,317,861,486,652,344,1082,1426,631,103,98,189,362,2991
```

We need someone to take our technical free throws. Is he a good free-throw shooter?
