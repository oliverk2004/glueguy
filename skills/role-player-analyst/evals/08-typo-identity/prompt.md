---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)"]
runs: 2
---

Can you analyse Player A's last three games for me? (NBA)

```csv
row_type,game,name,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,1,Player A,29:40,5,11,1,4,2,2,1,4,5,3,0,0,0,0,13
team,1,Team A,240:00,35,83,6,25,15,22,14,23,37,18,1,5,3,10,91
opponent,1,Team B,240:00,31,76,9,24,12,14,19,36,55,25,1,2,4,20,83
player,2,Player A,31:05,6,12,2,5,3,4,0,5,5,2,0,0,0,0,19
team,2,Team A,240:00,56,106,11,31,25,33,11,34,45,25,8,2,6,12,148
opponent,2,Team B,240:00,24,65,2,20,24,27,10,40,50,15,3,8,11,13,74
player,3,Player A,27:20,4,9,1,3,1,2,1,3,4,4,0,0,0,0,10
team,3,Team A,240:00,32,78,9,25,17,24,8,34,42,23,9,4,6,15,90
opponent,3,Team B,240:00,30,76,8,27,15,22,19,41,60,21,2,2,11,21,83
```
