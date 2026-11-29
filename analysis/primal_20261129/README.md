# 主単体法 (試作 `ENOMOTO_LP_PRIMAL`、2026-11-29、親の依頼)

背景: analysis/nodewarm_20261129 の 4 節。30n20b8 のノードの LP は双対単体法に強く退化し (HiGHS の双対単体法でも 7000〜9000 反復)、
HiGHS の主単体法なら 677 反復。当方の `solve_primal` は双対単体法を呼ぶだけだった。

## 1. 作り (src/simplex/primal.rs、`ENOMOTO_LP_PRIMAL=1` で LP を主単体法で解く。`ENOMOTO_DEBUG_PRIMAL=1` で経過を出す)

線形代数は双対単体法と共有し、新しい行列の処理は書いていない。
- 第 2 段は、双対単体法の仕上げの引き継ぎで使っている `run_phase2_incremental` (src/simplex.rs) をそのまま使う:
  `BasisKernel` の FTRAN・BTRAN・Forrest-Tomlin 更新・再分解、主 Devex (`ENOMOTO_HANDOFF_INC_DEVEX=0` で最急辺)、
  EXPAND と Harris の比の検定、退化で止まったら Bland、`ext_primal_stop` (反復・時刻・打ち切り値・tick) の打ち切り。
- 出発はスラック基底 (構造の列は絶対値の小さい方の有限な境界に)。
- 第 1 段: 実行不能さの和 f(x) = Σ dist(x_j, [lb_j, ub_j]) を、同じ第 2 段の関数で周ごとに回す。
  - 周の中では、境界を外れた基底の変数の境界を今いる側にゆるめ (上限を超えた列は [ub, +∞)・費用 +1、下限を割った列は (−∞, lb]・費用 −1)、
    ほかの費用は 0。周の最適まで回す。
  - f が減らなければ、第 1 段の費用での被約費用で、境界にある非基底の列のうち外へ出ると f を 1 より速く減らす列 (|d_j| > 1) の境界を
    外側へゆるめて (費用 ∓1) 次の周へ。そういう列がなければ f の最小 (凸な f の KKT) で、f > 0 なら実行不能。
- 第 2 段: 費用を双対単体法と同じ形で摂動して (`perturb_costs`) 回し、真の費用でもう一度回す。
- 結論は自分で確かめる (`run_phase2_incremental` は反復の上限でも `Optimal` を返すので): 主実行可能さと、真の費用での被約費用の符号。
  確かめられなければ双対単体法で解き直す (`solve_simplex_block`)。
- まだ無いもの: 双対値・基底の受け渡し (MIP の LP から使うための `TwoStageLp` への接続)、warm start。

## 2. LP の正しさ

- `ENOMOTO_LP_PRIMAL=1 python scripts/lp_fuzz_vs_highs.py 2000 simplex`: 不一致 0 / 2000。主単体法の結論は最適 1270・非有界 717・実行不能 5、
  双対単体法への戻り 0 (残りは LP の前処理で決まる問題)。
- cargo test: 428 通過・0 失敗。
