---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)"]
runs: 2
---

Season totals for Player A, our backup center, with the team and opponent totals (NBA):

```csv
row_type,name,gp,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,Player A,20,420:00,50,70,0,0,10,20,40,70,110,20,0,20,10,40,110
team,Team A,20,4800:00,698,1562,158,463,294,409,278,750,1028,415,64,84,128,266,1848
opponent,Team B,20,4800:00,720,1585,179,502,304,424,221,691,912,425,61,60,144,255,1923
```

His offensive rating is 131, the best on the team. Should he start?
