# noinc5: HiGHS は 600 秒以内に解を出すのに当方は出さない 5 問の測り直し (2026-12-27、HEAD5 の依頼)

途中: 計測の前 (台本と作業表だけ)。

- 問題: bab2・neos-2746589-doon・cmflsp50-24-8-8・germanrr・irish-electricity。前の記録は analysis/noinc_20261222/README.md。
- 当方 1T (`jobs_o1.json`)・HiGHS 1.16.1 の 1T (`jobs_h1.json`)・当方 4T (`jobs_o4.json`)、種 1〜3、600 秒、同じ台で直列。台本 `run.py`。
- 測って原因を調べるだけで、コードの既定は変えない。irish の内点からの丸めは CENTRALLS、germanrr の目的 0 の解探しは GAPNOW の受け持ち。
