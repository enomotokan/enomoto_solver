# 解探しに LCG の学んだ節・含意を使う (試作 `ENOMOTO_MIP_HEURCL`、2026-12-09)

親 (HEAD5) の依頼 (利用者の承認): ダイビング・FP・サブ MIP・FJ / Local-MIP が、潜る途中・丸め・近傍の固定で、学んだ節 (衝突の溜め)・含意の表・
LCG の根の固定を伝播に使っているかを一覧にし、使っていない所に足す (新しい印、既定は切)。

## 1. 調べ: 今どこで何を使っているか (事実、12-09 の `ccr-1beed81b-ex0uhq`)

前提 (analysis/knowstore_20261208 の地図から):
- 学んだ節は木の衝突の溜め `lit_conflicts` (`LitConflictPool`、スレッドごと) にある。木が学んだ節、ほかのスレッドから取り込んだ節、LCG の専用スレッドが
  木へ渡した節、再スタートで持ち越した節 (LCG1 `k`) が入る。印 (Global / Below(U)) は溜めに入れるときに数えるだけで、節ごとには持っていなかった
  (今回、枠ごとの印 `slot_u` を足した。下の 2 節)。
- 「知識の倉庫」(knowstore の設計) は設計だけで、まだ実装はない。節・含意の実体は上の溜めと、下の含意の表。
- 含意の表 `Domain.impl_adj` (0-1 の文字の組。前処理のプロービング・根の目的のプロービング・LEARN2 `t` の節) は定義域の伝播
  (`Domain::propagate`) の中で使われる。
- LCG の根の固定 (LCG の探索役・PRELCG の固定) は大域の境界 (`tighten_global`) に入るので、ノードの定義域から始めるものは全部それを見る。

| 解探し | 場所 | 定義域の伝播 (含意の表を含む) | 学んだ節 (`lit_conflicts`) | LCG の根の固定 (大域の境界) |
|---|---|---|---|---|
| ダイビング 8 種 (分数・ベクトル長・係数・擬似費用・誘導・Farkas・線探索・衝突) | `heuristics.rs` `dive` → `dive_try`・まとめ固定 → `dive_propagate` | 使う | **使わない** (既定は切の `DIVENOGOOD` の `p` だけが溜め全体を使う) | 使う (ノードの定義域から潜る) |
| 目的を外したダイビング | `obj_pscost_dive` → `dive_propagate` | 使う | 同上 | 使う |
| 伝播つきの丸め (FP 2.0 の丸め、simple rounding の道) | `propagate_rounding_from` | 使う | **使わない** | 使う |
| Feasibility Pump | `feasibility_pump` (丸めは上の `propagate_rounding`) | 使う | **使わない** | 使う |
| shift-and-propagate | `shift_and_propagate` | 使う | **使わない** | 使う |
| RENS・RINS の近傍の固定 | `propagated_fixings`・`capped_fixings`・`dive_neighbourhood` (rens_dive)・`heur_subfix` の subfix ダイビング・`heur_scip` の fix-then-submip・`lpbox` | 使う (矛盾する固定は外して続ける) | **使わない** | 使う |
| vbounds01 | `heur_scip.rs` `vbounds01_heur` | 写しの定義域に前処理の衝突の組 (`conflict_edges`) を足して使う | 使わない | 使う (写しの元が今の定義域) |
| サブ MIP の中 | `solve_submip_problem_body` → `solve_problem` | サブ MIP が自分で作る | **渡さない** (`RESTART_LITS` もサブ MIP では読まない。`p.conflict_edges` は問題の写しで渡る。`ENOMOTO_MIP_SUBMIP_CUTS` のときだけ LP のカットを行で渡す) | 境界の写しで渡る |
| FJ (前処理の後の FJ のスレッド) | `mod.rs`・`solver.rs` の FJ・FJ2 | 使わない (行と境界だけの局所探索) | 使わない | 前処理の後の境界だけ (木が始まる前に動くので、LCG の根の固定は見ない) |
| Local-MIP (木の中の役・サブヒューリスティクス) | `LocalMip::new(p, global_lo, global_up)` | 使わない | 使わない | 使う (大域の境界から始める) |

まとめ: 含意の表と LCG の根の固定は、定義域から始める解探しには既に届いている。**学んだ節は、どの解探しも (既定では) 使っていない。**
サブ MIP の中にも渡っていない。

## 2. 作り (`ENOMOTO_MIP_HEURCL=<文字>`、既定は切、`1` = `drns`)

(作りの説明は試作の確かめの後に書く)

## 3. 確かめ

## 4. 計測

## 5. FJ・Local-MIP
