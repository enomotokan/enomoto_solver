# 安全網: 返す解を一番外の求解の終わりで元の問題で確かめ直す (`ENOMOTO_MIP_FINALCHECK`、2026-12-09 から既定、親の依頼・利用者の承認)

## 1. ねらい

既定の 4T の誤答 (analysis/oneopt72_20261209、fuzz_bigbound の rc 種 72) では、受け取りの誤り (oneopt が確かめに落ちた解を残した) の解が、
前処理なしの解き直しの道を通って、元の問題で確かめられずにそのまま返った。返す前に元の問題で確かめる安全網を足す。

## 2. 返す前に元の問題で確かめていない返り道の洗い出し (`solve_problem`・`solve_problem_inner`)

| 返り道 | 前の確かめ |
|---|---|
| 前処理で縮んだ問題を解いて後処理で戻す | あり (`p.is_feasible(x, 1e-6)`。落ちたら直すか前処理なしで解き直す) |
| 前処理なしの解き直し (上が落ちたとき) | **なし** (`solver::solve(p)` の答えをそのまま返す) |
| 前処理で何も縮まなかった (`None`) | **なし** (`solver::solve(p)` の答えをそのまま返す) |
| 前処理の後の早い FJ の解が最適 (実行可能性の問題) | 後処理の確かめを通る (上の 1 行目と同じ道) |
| 格子で書き直した問題 (`ENOMOTO_MIP_HNFPRE_LAT`、試作) | あり (`p.is_feasible(x, 1e-6)`) |
| 根の LP が破綻したときのかけ直しなしの解き直し (`PROBE_REPRESOLVE`、試作) | 内側の道による |

木の暫定解は受け取り (`try_incumbent`) で今の問題について確かめるので、確かめのない道でも普通は正しい。
誤りがあると (今回の oneopt のように) そのまま返る。

## 3. 直し (src/mip/mod.rs の `solve_problem` の終わり、[`final_check`])

- 一番外の求解 (サブ MIP・再スタートの子でない) の終わりで、返す解を元の問題で確かめる。全部の返り道がここを通る。
- 許容は後処理の後の確かめと同じ `p.is_feasible(x, 1e-6)`。新しい閾値はない。
- 落ちたら解を返さず (`x`・目的値なし)、`Optimal` なら `NotSolved` にする (下界はそのまま)。時間切れなどの状態はそのまま。
  落ちたときは、ログの設定によらず `MIP: FINALCHECK: ...` を 1 行出す。
- `ENOMOTO_MIP_FINALCHECK=0`・`off` で前の形。

## 4. 確かめ

- 単体の確かめ `final_check_drops_solutions_infeasible_in_the_original_problem` (実行不能な解: 最適 → 解けず・下界を残す、時間切れ → 解なし、実行可能な解はそのまま)。
- fuzzthreads の 16 本 (既定、本当の 1T・4T、`fuzz_default_t1.out`・`fuzz_default_t4.out`、fuzz_bigbound を含む): 32 行とも誤答 0。安全網が働いた回は 0
  (oneopt の直しの後なので、返す解は全部元の問題で実行可能だった)。
- check_default 全部一致 (`check_default.out`。答えは変わらない)。
- cargo test 485 通過 (`scripts/push_checked.sh`)。
