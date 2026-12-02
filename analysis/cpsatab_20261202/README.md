# CP-SAT の解析 (第 2 段): どの部品が解を出しているか・部品を外す試し (2026-12-02)

第 1 段 (analysis/cpsat_20261202) で、4 スレッドの一般整数を含む問題 (int 類) は CP-SAT が明らかに良かった。
その差がどの部品から来るかを、CP-SAT のログ (`log_search_progress`) と部品を外す試しで調べる。
ortools 9.15.6755 (`pip download` で 1 度落として `--no-index` で入れた)。問題の読み込みは第 1 段と同じ (model_builder → solver "sat")。

- one.py: 1 回解いて、改善解の行 `#数字 秒 best:値 next:[...] 部品名` から (秒, 値, 部品名) を取る。ログは logs/*.log.gz (コミットしない)。
- run1.sh → res1.jsonl: 1 節。summ1.py → summ1.txt。

## 1. 改善解を出した部品 (13 問 × {4 ワーカー 種 1〜3, 8 ワーカー 種 1, 1 ワーカー 種 1} × 60 秒、65 回、crash 0)

問題: CP-SAT が勝った comp07-2idx・comp21-2idx・splice1k1・supportcase6・neos-662469・nursesched-medium-hint03・square47・
cryptanalysiskb128n5obj16・highschool1-aigio・mzzv11・wachplan・30n20b8 と、当方が勝った proteindesign122trx11p8。

4 ワーカーの CP-SAT の組 (ログの表): 問題全体の作業者 `core`・`default_lp`・`no_lp`、最初の解の `fj`、交互に回る
`feasibility_pump`・`graph_arc_lns`・`graph_cst_lns`・`graph_dec_lns`・`graph_var_lns`・`ls` (違反の局所探索)・`rins/rens`・`rnd_cst_lns`・`rnd_var_lns`。
1 ワーカーは `main` の 1 つだけ (LNS も FJ もない)。

改善量の取り分 (1 回の最初の解から最後の解までの改善を 1 とした各部品の割合を、問題ごとに回の平均にして問題について足した値。解の出た 11 問、summ1.txt):

| 部品の組 | 4 ワーカー | 8 ワーカー |
|---|---:|---:|
| 変数で選ぶ LNS (rnd_var・graph_var) | 3.70 | 2.55 |
| 制約で選ぶ LNS (rnd_cst・graph_arc・graph_cst・graph_dec) | 3.09 | 3.08 |
| rins/rens (LP・pump) | 0.06 | 0.49 |
| 問題全体の作業者 (core・no_lp・default_lp・quick_restart・reduced_costs) | 3.48 | 3.96 |
| 違反の局所探索 (ls_*) | 0.68 | 0.90 |

- **改善の 6 割は LNS** (4 ワーカーで 6.85 / 11)。中でも `rnd_var` (無作為に選んだ変数を外す) が最大 (2.31)。制約で選ぶ近傍 (当方にない) も合わせて 3.09 あり、
  変数で選ぶ近傍と同じくらい効いている。問題ごとの上位: highschool1-aigio・comp07/21-2idx・nursesched・neos-662469 は `rnd_var`、
  supportcase6 は `rnd_cst`・`graph_dec`、mzzv11 は `graph_var`・`graph_arc`。
- **最初の解はほとんど FJ** (`fj_restart*`、4 ワーカーで 13 問中 約 8 問)。前処理のすぐ後に出る (comp07-2idx 1.3 秒・comp21-2idx 0.7 秒・mzzv11 2.2 秒・neos-662469 3.6 秒)。
  1 ワーカー (`main` だけ) では comp07-2idx 30.9 秒・neos-662469 55.5 秒・nursesched は解なし。FJ が出せないのは nursesched (core・rens_pump) と square47 (no_lp、26〜30 秒)。
- 問題全体の作業者では `core` (目的の下界を上げる探索) と `no_lp` が多く、splice1k1 は `no_lp`・`default_lp`、square47 は `no_lp`・`quick_restart`。
- 違反の局所探索 (`ls_restart*`) は改善の回数は多い (4 ワーカーで 300 回近く) が、改善量の取り分は小さい (0.68)。
- 1 ワーカーの CP-SAT は LNS・FJ がなく、第 1 段で 1 スレッドは当方が良かったことと合う (例 comp07-2idx: 1T は当方 723 対 CP-SAT 1017、4T は当方 26 対 CP-SAT 6)。
- cryptanalysiskb128n5obj16 は CP-SAT の前処理で解けて改善解の行がない (目的値 0)。wachplan は当方も同じ値 (−8) で、差は最適の証明。
