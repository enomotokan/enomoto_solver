# 境界・右辺・範囲の絶対値 1e20 以上を無限大とみなす (2026-12-29、利用者の承認。開発の枝だけ、0.3.10 には入れない)

HiGHS の `infinite_bound` の既定 (1e20) にそろえた。前は有限の値として読み、`min x, x >= -1e30` に「最適 -1e30」と答えていた (HiGHS は非有界)。

- 入口: MPS の読み込み (`src/mps.rs`) と `add_variable`・`add_constraint` (`src/model.rs`)。判定は `types::normalize_bounds` の 1 か所。LP 形式のファイルの読み込みは元々ない。
- 範囲 (`RANGES`) は、行に当てた後の両端で見る。
- 逆向き (下限が 1e20 以上・上限が -1e20 以下、`== 1e30`、`FX 1e30`) は、HiGHS 1.16.1 がモデルを受け付けずにエラーを返すので、こちらも `ValueError`。
  前は明示の `inf` でも受け付けていたので、`add_variable(float, inf, inf)` や `x >= inf` もエラーに変わった。
- 何も縛らない行 (`<= 1e30` など) は捨てる。係数と目的の係数は変えない。`readModel` の後や `add_variable` の戻り値の `lb`・`ub` は、無限大にそろえた後の値。

確かめ:

- MPS の 21 通り (行の種類・範囲・境界の型) と API の形を HiGHS 1.16.1 の読んだ結果と見比べ、同じになることを試験にした (`mps::tests::huge_bounds_are_infinite`、`tests/test_model.py`)。
  違いは前からのもの (整数列の非有界は、HiGHS は「実行不能か非有界」、こちらは区別を頼めば「非有界」)。
- 手元の MPS 429 本 (`.miplib_cache` と tests/data) に、1e19 以上の境界・右辺・範囲は 0 個。check_default は 6 問とも一致。
- pytest 128 件、cargo test は push_checked.sh で全部通過。
- fuzz 一式 (`scripts/fuzz_all.sh`) 1T・4T: 落ちた走は 0。残る食い違いは fuzz_slack2 の 1 件と fuzz_smallcoef の 8〜9 件で、この変更だけを外した版でも同じ問題が出る (小さい係数の、許容で答えが変わる問題)。
