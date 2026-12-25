# PAIRROW の切・入・ecn を、いまの先端で比べる (2026-12-25 から、SWEEP-CUTS)
HEAD5 の依頼。FVQq の計測で swath3 の 1T は切のほうが速かったので、「入れていること自体が得か」を確かめる。

- 版: 先端 dc3659bc6e + `../ecn23/pairdiag.patch` (samec.patch の直しは先端に入っている)。腕は 切 (`0`)・入 (`1`、既定)・`ecn`。
- 問題: `../ecn23/problems.txt` の 23 問から swath3 (FVQq が測る) を除いた 22 問。`precount.py` の数え (種 4、`precount.jsonl`) で、4T・1T とも 22 問全部で切と入の前処理が違う
  (neos-2294525-abba・neos-4338804-snowy は組・行・列の書き出しは同じで、ログの行だけ違う)。23 問は P58 の外で PAIRROW が当てはまる問題なので、P58 全体への効きはこの計測では分からない。
- `ecn` を回すのは前処理が入と違う問題だけ: 4T は neos-3209519-ruhr・ns2071214・satellites2-60-fs・swath2、1T は neos-3209519-ruhr・ns2071214。
- 走り: `python3 drive.py <4|1> <区切りの分>`。600 秒、種 4〜6、直列。種 4 でどの腕も時間切れの問題は種 5・6 を省く。結果は `../res_onoff_t{4,1}.jsonl`、ログは `../logs/{off,in,ecn}{4,1}_*`。
