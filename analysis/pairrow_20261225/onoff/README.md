# PAIRROW の切・入・ecn を、いまの先端で比べる (2026-12-25 から、SWEEP-CUTS)
HEAD5 の依頼。FVQq の計測で swath3 の 1T は切のほうが速かったので、「入れていること自体が得か」を確かめる。

- 版: 先端 dc3659bc6e + `../ecn23/pairdiag.patch` (samec.patch の直しは先端に入っている)。腕は 切 (`0`)・入 (`1`、既定)・`ecn`。
- 問題: `../ecn23/problems.txt` の 23 問から swath3 (FVQq が測る) を除いた 22 問。`precount.py` の数え (種 4、`precount.jsonl`) で、4T・1T とも 22 問全部で切と入の前処理が違う
  (neos-2294525-abba・neos-4338804-snowy は組・行・列の書き出しは同じで、ログの行だけ違う)。23 問は P58 の外で PAIRROW が当てはまる問題なので、P58 全体への効きはこの計測では分からない。
- `ecn` を回すのは前処理が入と違う問題だけ: 4T は neos-3209519-ruhr・ns2071214・satellites2-60-fs・swath2、1T は neos-3209519-ruhr・ns2071214。
- 走り: `python3 drive.py <区切りの分> [4t|1t]`。600 秒、種 4〜6、直列。順と省き方は `drive.py` の頭に書いた。結果は `../res_onoff_t{4,1}.jsonl`、ログは `../logs/{off,in,ecn}{4,1}_*`。
- 台の分担 (2026-12-26 から): 4T は SWEEP-CUTS、1T は NODECUTS の台。1T の種 4 の nh97_tension・neos-2987310-joes・swath2・neos-1396125・mc7 だけは SWEEP-CUTS の台で済んだ。同じ (問題, 種) の腕は同じ台で回す。
- 2026-12-26 04:03 UTC に SWEEP-CUTS の台が再起動した。4T 種 4 の neos-5078479-escaut は切が前、入が後。
