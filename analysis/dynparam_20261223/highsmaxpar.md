# カットの候補 4: HiGHS の点数の選びの平行度の上限 `ENOMOTO_T_CUTSEL_HIGHS_MAXPAR` 0.5 (CONFLEVELS、2026-12-23、HEAD5 の割り当て)

## 1. 比べの組み方 (計測の前に書いた)

- 腕: half (0.25)・def (0.5)・dbl (1.0、平行度では落とさない)。SWEEP-CUTS の数え (sweep_cuts.md 3.1 節) と同じ振り幅。1T、300 秒、種 1〜3、1 本ずつ。
- 問題: 数えでこの値を通る 23 問のうち、3 秒以上かかる 17 問 (数えの走の秒) と dcmulti。残り 5 問は 2 秒以下で、(秒 + 10) の比では差が見えない。
  - 主 (16 問): gen-ip054・assign1-5-8・ns1116954・h80x6320d・neos-860300・mzzv42z・physiciansched6-2・neos17・binkar10_1・rout・neos-3083819-nubu・nu25-pr12・misc07・qnet1・exp-1-500-5-5・dcmulti。
    dcmulti は、SWEEP-CUTS が挙げた「変わる 15 問」に入っているので、計測の前に足した。SWEEP-CUTS の 15 問から mc11・timtab1 を除いた 13 問 (主から gen-ip054・assign1-5-8・ns1116954 を除いた組) の比も並べる。
  - 参考 (2 問): mc11・timtab1。種で大きく揺れると分かっている (poolcuts.md 5 節)。noswot も揺れるが、この値を通らないので入れない。
- 主の数字は、参考の 2 問を除いた比 (HEAD5 の指定)。種ごとの比、同じ道筋の組を 1 とした比も並べる。
- 前の記録: 似た値 `CUTSEL_MAXPAR` は、得損が種で入れ替わって閉じた (cutcount.md 4 節)。この値の既定 0.5 は 2026-12-13 に 0.1 から変えたもので、
  P58 + lcgproof 60 秒の比は 1T 1.020・4T 0.992 / 1.002 (analysis/combo_20261213/README.md)。

`highsmaxpar/jobs_arm_s*.json`、集計は `poolcuts/arm_ana.py`。
