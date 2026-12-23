# 不採用の試作を src から消す片付け (Gkoa、2026-12-23 から、HEAD5 の依頼)

不採用になった試作の印を、コードごと消します。analysis/ の記録は消しません。

進め方 (HEAD5 の指示):
- 重ならないものから、5 つほどずつの小さいコミットに分けて消します。
- コミットごとに check_default (`analysis/protoscreen_20261124/check_default.py`、基準とノード数まで一致) と cargo test を確かめ、最後に fuzz 1T・4T を回します。
- 既定の道筋が 1 つでも変わったら、そのコミットは入れずに調べます。
- 開発中の人と重なる所は後回しにします。
  - solver.rs の再スタート: GcYE・HNG2
  - 強分枝: FinV・FVQq
  - 行の保持: GGo5
  - OBJPROBE: HNG2

消さないもの (候補か開発中):
- PRBEXT2 の e/f/g、IBYLD の h と PRBSIMPLE=fn
- SBCAPLB、RR2FIX、ROWKEEP の r/c、LU_EXTEND、RSTNB、PRR_SMALLER、RHDIVE、SBLPP、CLIQACT、OBJPROBE_P、PLSB
- 診断の印 (DIAG・DEBUG・TRACE など)

## 1. 一覧 (版 092d9cf64 で `grep -rn ENOMOTO_..` から)

| 印 | 環境変数 | 触るファイルと関数 | 重なり | 順 |
|---|---|---|---|---|
| CUTPOOL_PROP_BE | `ENOMOTO_MIP_CUTPOOL_PROP_BE`・`ENOMOTO_T_MIP_CUTPOOL_PROP_BE_TW` | solver.rs: `cpbe`・`Solver::cpbe_cost`・`propagate_cut_pool`・`propagate_cut_pool_incr` | なし (Gkoa が足したもの) | 1 |
| SYM_UNION | `ENOMOTO_MIP_SYM_UNION` | mod.rs: `sym_union` と根の対称性の枝、symmetry.rs: `union_generators` とその試験、solver.rs: `depdrop_sym_view` | なし (Gkoa が足したもの) | 1 |
| PLUNGEDEEP | `ENOMOTO_MIP_PLUNGEDEEP` (`_TRACE` は診断) | plunge.rs (`Plunge`)、queue.rs: `holds`、solver.rs: `prune_queue`・`run` | 潜り (`l` は残すと plunge_20261222 にある。中を見て決める) | 1 |
| HSTREE | `ENOMOTO_MIP_HSTREE` | hstree.rs、solver.rs: `run`・`treerens_tick`、alns_cp.rs: `arm_on`、heuristics.rs: `alns` | なし | 1 |
| CUTNOCAP | `ENOMOTO_MIP_CUTNOCAP` | separation.rs: `cutnocap`・`root` | なし | 1 |
| SUBROOT | `ENOMOTO_MIP_SUBROOT` | mod.rs: `subroot_on`・`subroot_has`・`solve_mip_inner`・`solve_problem_inner`、solver.rs: `MipParams`・`run`・`submip_base`、prelcg.rs: `round_inner`、heuristics.rs | なし | 2 |
| RBAL の c/① | `ENOMOTO_MIP_RBAL` (`_DEBUG` は診断) | rbal.rs、separation.rs: `root_cut_loop_inner`、solver.rs: `run` | なし (残す文字があるか中を見る) | 2 |
| 古い PRBGAIN | `ENOMOTO_MIP_PRBGAIN` | prelcg.rs、mod.rs: `enum_row_key` 付近 | PRBEXT2 の e/f/g と同じ所 (prelcg.rs) | 2 |
| recut・ROOTRECUT | `ENOMOTO_MIP_ROOTRECUT` (`DIAG_RECUT*` は診断) | rootrecut.rs、separation.rs: `delete_lp_rows`・`pool_select_round`、queue.rs: `prune`、solver.rs: `root_redcost_fixing`・`run` | なし | 2 |
| NODESEPCAP の u/a | `ENOMOTO_MIP_NODESEPCAP` | separation.rs: `nsc_observe`・`nsc_age_without_add`・`node_cut_round_global`・`localcut_on`、solver.rs: `finish`・`run` | 残す文字があるか中を見る | 2 |
| CUTSEL の足切り | `ENOMOTO_T_CUTSEL_MIN_REL=0` の枝・`ENOMOTO_MIP_CUTSEL_ADAPT`・B | separation.rs: `cutsel_adapt_on`・`select_cuts*` | 中を見て決める (MIN_REL の既定の値の枝は残す) | 3 |
| nestmin・nestwide と外側の -sc | (コードはなく、環境変数の組。`ENOMOTO_MIP_SUBMIP_HIGHS` の `c` を外す形) | heuristics.rs (`hs_drop`) | 消すコードがあるか確かめる | 3 |
| PRBEXT2 の a/w/b | `ENOMOTO_MIP_PRBEXT2` | mod.rs: `prbext2`、prelcg.rs: `lcg_probe`、lcg.rs: `probe_sweep`・`edge_room` | e/f/g は残す | 3 |
| SUBGATE | `ENOMOTO_MIP_SUBGATE` | submipgate.rs、heuristics.rs: `rins_highs`・`root_reduced_cost_inner`・`poll_found_solution`、heur_scip.rs: `lp_face` | なし | 3 |
| IBYLD の s/r/q | `ENOMOTO_MIP_IBYLD` | ibyld.rs、separation.rs: `ibyld_observe`・`root_cut_loop`・`separate` | h は残す | 3 |
| FJLCG1T | `ENOMOTO_MIP_FJLCG1T` | fjlcg1t.rs、fjlcg.rs、prechain.rs、solver.rs: `attach_prechain`・`join_fj_thread`・`poll_lmip_thread`・`stop_helper_threads` | GZRx の gp の直し (12-22) の後 | 4 |
| SUBCUTW | `ENOMOTO_MIP_SUBCUTW` | mod.rs: `subcutw`、separation.rs、heuristics.rs: `rens_hs`、solver.rs: `try_incumbent` | なし | 4 |
| LCGBANK_FIX の b | `ENOMOTO_MIP_LCGBANK_FIX` の `b`・`ENOMOTO_MIP_LCGBANK_FIXB` | hybrid.rs: `lcgbank_fix`・`lcgbank_fixb`、solver.rs: `lcg_bank_tick` | 既定の文字 (ac) は残す | 4 |
| RSTNOFJ | `ENOMOTO_MIP_RSTNOFJ` | solver.rs: `rstnofj_on`・`run`・`t1_fj_lmip_mix` | 再スタート (GcYE・HNG2) | 後回し |
| RSTINC | `ENOMOTO_MIP_RSTINC` | solver.rs: `maybe_restart`、mod.rs: `rstinc_on` | 再スタート (GcYE・HNG2) | 後回し |
| GAP1=uwr | `ENOMOTO_MIP_GAP1` の u・w・r | solver.rs: `gap1_lp_probe`・`select_branch*`、queue.rs、pseudocost.rs | 強分枝 (FinV・FVQq) | 後回し |
| OBJPROBE_J | `ENOMOTO_MIP_OBJPROBE_J` | solver.rs: `objprobe_*` | OBJPROBE (HNG2) | 後回し |
| TSBE | `ENOMOTO_MIP_TSBE` | tsbe.rs、solver.rs: `tree_sep_*`、rowkeep.rs: `rk_tree_obs` | 行の保持 (GGo5) | 後回し |
| ENUMLEAF・REPRBNBR | (src にない。prepass1_20261222 §7.2・7.3 で入れずに捨てた) | — | — | 不要 |

## 2. 不採用の一覧 (消したコミット)

| 印 | 消したコミット | check_default | cargo test |
|---|---|---|---|
