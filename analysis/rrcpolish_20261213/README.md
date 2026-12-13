# RRCPOLISH: 根の被約費用のサブ MIP の解を FJLCG で磨く (2026-12-13、HEAD5 経由の利用者の依頼)

試作 `ENOMOTO_MIP_FJLCG` の文字 `r` (既定は切)。コードは `src/mip/heuristics.rs` の `Solver::rrc_polish` (呼ぶのは `root_reduced_cost_inner` の
サブ MIP の直後)。FJLCG の呼び方は EwwjY (wt_e) に確かめた。

## 0. きっかけ

- 根の終わりで HiGHS は L (サブ MIP、根の被約費用の近傍) だけが解を持っていた問題がある: cmflsp50-24-8-8・germanrr・icir97_tension・
  milo-v12-6-r2-40-1・momentum1・lotsize・dano3_5・istanbul-no-cutoff (問題の組 `rrc8`)。
- 根の被約費用のサブ MIP は FcsJ の試作 `ENOMOTO_MIP_RRCMORE` (成果のある間ノードの上限を延ばす) で長く回せる。その出した解を、FJLCG の部品
  (解探し向きの LCG `fjlcg::PLcg` と Local-MIP) で短く磨く組み合わせを試す。

## 1. 形 (`r`)

- 根の被約費用のサブ MIP (`solve_submip`) が解を出したら (外側の求解だけ)、その暫定解を始点に次の 1 巡を回す。
  1. 解探し向きの LCG (`PLcg`) を 1 回 (再スタート 1 回)。phase を暫定解に置く (暫定解の周り)。範囲は根の大域の境界 (サブ MIP の近傍の
     外にも出られる)。閉じたら (打ち切りより良い解がない) 以後 LCG は回さない。
  2. Local-MIP をこの巡の最良の解から (`set_start`)、`run_work` で回す。
  - 良い解は `try_incumbent` で主の暫定解に入れる。
- 巡で暫定解が良くなる間だけ続け、良くならなかった巡で止める (回数の上限は置かない。時間の上限 `time_up` は見る)。
- 1 巡の手間の予算は LCG・Local-MIP とも `ENOMOTO_T_MIP_FJLCG_R_SECS` (既定 0.5) × 1e9 の手間 (ticks)。壁時計で切らないので 1T の道筋は
  決まる (LCG は壁時計でも予算の 10 倍で止める安全網がある)。
- FJ は回さない: `fj2_search_from` は壁時計で止まる (`ENOMOTO_MIP_TICKS` の `j` のときだけ手間) ので、1T の決定性のため Local-MIP だけにした。
  `proprepair::repair` (LCG の伝播 → FJ・Local-MIP) は主の LCG の口が要るので、この段では使わない (EwwjY の答え: 直に呼んでよい)。
- 記録 (`ENOMOTO_MIP_LOG`): `MIP:   FJLCG r (root reduced cost polish): 巡 rounds, LCG improved 回, Local-MIP improved 回, LCG closed 真偽,
  始めの値 -> 終わりの値 (秒)`。

## 2. 計測 (`run.py`)

- 腕: `def` (既定)・`m` (RRCMORE だけ)・`mr` (RRCMORE + `r`、組み合わせ)・`r` (磨きだけ)。末尾 `_t1`・`_t4` でスレッド数。
- 問題の組: `rrc8` (上の 8 問)・`p58`。
- 例: `OPENBLAS_NUM_THREADS=1 PYTHONPATH=<ビルド> python analysis/rrcpolish_20261213/run.py rrc8_t1 def_t1,m_t1,mr_t1 1 rrc8 600`
- 結果の `result.lcgp` に、ログの `FJLCG r`・`RRCMORE`・`root reduced cost` を含む行 (最後の 8 行) を残す。

## 3. 動作確認 (1T)

- mas74 (20 秒): サブ MIP の解 12545.08 から 1 巡 (0.18 秒)、LCG・Local-MIP とも良くできず止まった。
- lotsize・germanrr・istanbul-no-cutoff (120 秒): この版では根の被約費用のサブ MIP が解かれない (lotsize は固定率 0.28 < 0.3 で飛ばす)
  か、120 秒では根の終わりに届かず、磨きは動かなかった。結果は既定と同じ。

## 4. 確かめ (fuzz)

- `fuzz.sh r` (ENOMOTO_MIP_FJLCG=r・ENOMOTO_MIP_RRCMORE=1、1T・4T、f9c6e4635): tiny・highs・objint 2 本・slack・domcol・eqlit・fc・bigbound・
  bigm・対称 2 本・rcbig・symrestart の全部で誤答 0 (tiny の REFBAD 1 は比べ先の HiGHS の誤り 134 番で、既定でも出る)。cargo test 530 本が通った。
- fuzz の問題は小さく、根の被約費用のサブ MIP まで届くものは少ない。磨きの道の確かめは主に計測の答え合わせ (最適値の食い違いの有無) による。
