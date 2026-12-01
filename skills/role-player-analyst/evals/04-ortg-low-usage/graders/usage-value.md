---
type: regex
target: last_message
match: contains
flags: i
---

(?<![\d.,])(10[.,]8|10[.,]9|11[.,]0)(?!\d)|(?<![\d.,])11\s?(%|percent)|(?<![\d.,])0?[.,](108|109|110)(?!\d)
