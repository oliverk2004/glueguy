---
type: regex
target: last_message
match: contains
flags: i
---

(?<![\d.,])(48[.,]9|49[.,]0|49[.,]1)(?!\d)|(?<![\d.,])49\s?(%|percent)|(?<![\d.,])0?[.,](489|490|491)(?!\d)
