---
max_turns: 30
timeout_seconds: 600
allowed_tools: [Skill, Read, Write, "Bash(python:*)", "Bash(python3:*)", "Bash(py:*)"]
runs: 2
---

Player A's games so far (NBA):

```csv
row_type,game,name,min,fgm,fga,fg3m,fg3a,ftm,fta,orb,drb,reb,ast,stl,blk,tov,pf,pts
player,1,Player A,28:00,5,7,1,2,2,2,1,4,5,3,1,0,0,0,13
team,1,Team A,240:00,45,94,7,29,21,25,16,39,55,26,2,3,7,13,118
opponent,1,Team B,240:00,36,77,9,28,15,21,8,36,44,22,2,4,3,10,96
player,2,Player A,22:00,1,6,0,3,0,0,0,3,3,2,0,0,0,0,2
team,2,Team A,240:00,35,80,10,28,18,24,12,35,47,26,5,3,7,11,98
opponent,2,Team B,240:00,35,80,7,29,19,21,11,36,47,22,4,6,7,5,96
player,3,Player A,15:00,2,3,1,1,0,0,1,1,2,1,0,0,0,0,5
team,3,Team A,240:00,40,75,11,18,18,21,7,32,39,17,3,6,7,16,109
opponent,3,Team B,240:00,36,80,3,19,31,36,14,30,44,19,4,1,7,8,106
player,4,Player A,31:00,3,13,1,6,2,4,1,5,6,4,2,0,0,0,9
team,4,Team A,240:00,45,92,11,33,15,23,9,46,55,30,4,6,5,11,116
opponent,4,Team B,240:00,40,90,7,20,14,18,8,35,43,24,3,1,7,7,101
player,5,Player A,9:00,1,1,1,1,0,0,0,1,1,0,0,0,0,0,3
team,5,Team A,240:00,30,64,9,19,17,21,11,41,52,23,5,2,7,11,86
opponent,5,Team B,240:00,35,86,14,37,17,25,13,23,36,25,2,1,9,13,101
```

I worked out his true shooting percentage game by game: 82.5, 16.7, 83.3, 30.5, 150.0. That averages 72.6 %, so he is an efficient scorer, right?
