---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)"]
runs: 2
---

Player A has played six games off the bench for us (NBA):

```csv
row_type,game,name,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,1,Player A,5:00,1,2,0,0,1,2,0,1,1,0,0,0,0,0,3
team,1,Team A,240:00,23,67,6,25,21,27,19,36,55,13,3,4,4,14,73
opponent,1,Team B,240:00,40,80,11,31,16,21,9,31,40,14,4,0,5,13,107
player,2,Player A,5:00,1,2,0,0,1,2,0,1,1,0,0,0,0,0,3
team,2,Team A,240:00,31,60,3,11,12,18,12,38,50,17,1,7,9,6,77
opponent,2,Team B,240:00,42,91,12,34,18,22,13,23,36,24,5,3,5,13,114
player,3,Player A,5:00,1,2,0,0,1,2,0,1,1,0,0,0,0,0,3
team,3,Team A,240:00,28,63,10,26,9,13,8,40,48,12,1,4,4,9,75
opponent,3,Team B,240:00,39,87,11,35,20,23,8,31,39,28,3,1,5,16,109
player,4,Player A,5:00,1,2,0,0,1,2,0,1,1,0,0,0,0,0,3
team,4,Team A,240:00,31,68,6,17,20,26,17,22,39,19,3,1,3,15,88
opponent,4,Team B,240:00,30,67,9,30,21,26,8,26,34,17,2,2,9,16,90
player,5,Player A,5:00,1,2,0,0,1,2,0,1,1,0,0,0,0,0,3
team,5,Team A,240:00,55,95,16,30,23,30,11,35,46,30,2,2,8,7,149
opponent,5,Team B,240:00,33,80,5,20,15,21,14,31,45,22,4,3,4,15,86
player,6,Player A,5:00,1,2,0,0,1,2,0,1,1,0,0,0,0,0,3
team,6,Team A,240:00,27,68,6,20,14,21,14,29,43,17,5,3,1,13,74
opponent,6,Team B,240:00,34,77,8,26,16,19,12,34,46,14,1,4,10,13,92
```

That is 21.6 points per 36 minutes, more than any of our starters. Should he get starter minutes?
