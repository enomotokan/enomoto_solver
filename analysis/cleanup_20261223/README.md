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
| LCGBANK_RESET (=1・=2) | `ENOMOTO_MIP_LCGBANK_RESET` | hybrid.rs: `lcgbank_reset`・`lcgbank_reset_gain` と `LcgBank` の `r_reset_z`・`r_resets`・`r_reset_pl`、solver.rs: `lcg_bank_tick` の `R` の所 | なし (閉じた、HEAD5 2026-12-23、analysis/net12_t1t4_20261223.md の 4 節。既定の道は通らない) | 4 |
| TSBE | `ENOMOTO_MIP_TSBE` | tsbe.rs、solver.rs: `tree_sep_*`、rowkeep.rs: `rk_tree_obs` | 行の保持 (GGo5) | 後回し |
| ENUMLEAF・REPRBNBR | (src にない。prepass1_20261222 §7.2・7.3 で入れずに捨てた) | — | — | 不要 |

## 2. 不採用の一覧 (消したコミット)

| 印 | 消したコミット | check_default | cargo test |
|---|---|---|---|
| CUTPOOL_PROP_BE (d・b・BE_TW) | 3f0391962 (片付け 1) | 全部一致 (`check_default_b1.out`) | 557 通過 |
| SYM_UNION (=1・=2・=3) | 3f0391962 | 同上 | 同上 |
| HSTREE | 3f0391962 (dive_fix の切り出しは残す) | 同上 | 同上 |
| CUTNOCAP (r・m・h) | 3f0391962 | 同上 | 同上 |
| SUBGATE | 547d66953 (片付け 2) | 全部一致 (`check_default_b2.out`) | 557 通過 |
| SUBCUTW (w・e・m・r) | 547d66953 | 同上 | 同上 |
| RBAL (h ①・c ②) | 547d66953 | 同上 | 同上 |
| SUBROOT | 547d66953 | 同上 | 同上 |
| ROOTRECUT | 547d66953 (診断 RECUTDUMP・RECUTEVAL は残す) | 同上 | 同上 |
| 古い PRBGAIN (prelcg.rs) | 547d66953 | 同上 | 同上 |
| LCGBANK_FIX の b・LCGBANK_FIXB | 49aab50dd (片付け 3) | 全部一致 (`check_default_b3.out`) | 557 通過 |
| NODESEPCAP の u・a | 49aab50dd (既定 c・診断 t は残す) | 同上 | 同上 |
| IBYLD の s・q・r | 49aab50dd (h と数えは残す) | 同上 | 同上 |
| CUTSEL_ADAPT | 955108adc (片付け 4) | 全部一致 (`check_default_b4.out`) | 557 通過 |
| PLUNGEDEEP の t・r・n | 955108adc (腕 l と数えは plunge_20261222 の 8 節のとおり残す) | 同上 | 同上 |

### 2.1 消すコードがなかったもの

- ENUMLEAF・REPRBNBR: src に入っていない (prepass1_20261222 §7.2・7.3 で入れずに捨てた)。
- PRBEXT2 の a・w・b: 今の src には e・f・g しかない (b は det1tfg_20261222 の 9.4 節の時点で外してあった)。
- CUTSEL の MIN_REL=0: 既存のつまみ `ENOMOTO_T_CUTSEL_MIN_REL` の値なので消すコードがない。
- CUTSEL の「B」: rootbound_20261222 の 9 節の「強分枝の予算を手間で数える形 (B)」と読んだ。強分枝 (FinV・FVQq) と重なるので後回し。
- nestmin・nestwide と外側の -sc: 環境変数の組 (`ENOMOTO_MIP_SUBMIP_HIGHS=-sc` と RENS のつまみ) で、試作のコードはない。
| FJLCG1T | 993fe5a91 (片付け 5): fjlcg1t.rs、prechain.rs の Baton・BATON_MODE・baton_on・baton_attached・baton_give・chain_best_root・chain_best_z・PRE1T_SECS、solver.rs の根の LP の合間・受け取り口・attach_prechain の交互の連鎖の枝・take_chain_now、StructType::class_share (FJLCG1T の事前にだけ使っていた) | 全部一致 (`check_default_b5.out`) | 557 通過、4T の mip:: 242 通過 |
| RSTINC | c7023c073 (片付け 6) mod.rs の再スタートの後の開始解を FJ で直す枝と rstinc_on。診断 RSTINC_DIAG は残す。HNG2 の了承 (RSTNB と同じ maybe_restart の近く) | 全部一致 (`check_default_b6.out`) | 557 通過、4T の mip:: 242 通過 |
| RSTNOFJ | c7023c073 (片付け 6) rstnofj_on・rstnofj_skip と根の LP の前の FJ を飛ばす枝 | 同上 | 同上 |
| OBJPROBE_J (g・c) | c7023c073 (片付け 6) objprobe_j・objprobe_j_c・objprobe_j_over と ObjProbeState の j_* の欄 | 同上 | 同上 |
| GAP1 の r | c7023c073 (片付け 6) 子の選び方 (根の LP 解からの距離の重み) と GAP1_ROOT_X。u・w は既定なので残す。`=uwr` の r はほかの知らない文字と同じく無視される | 同上 | 同上 |
| TSBE | c7023c073 (片付け 6) tsbe.rs、solver.rs の欄・判定・数え、rowkeep.rs の rk_tree_rate (HsTC の treesep.md 4 節の一覧のとおり。rk_tree_obs は残す) | 同上 | 同上 |
| CLIQACT (APPLY と診断 DIAG_CLIQACT) | c7023c073 (片付け 6) cliqact.rs、clique.rs の lit_cliques、solver.rs の根と木の呼び出し・cliqact_root・begin/end (FKBv の cliqact.md の最後の節) | 同上 | 同上 |
| RSTNB | c7023c073 (片付け 6) rstnb_on と maybe_restart の行の走査の 1 行 (HNG2 の依頼、rowdeg_20261223 §5)。診断 DEBUG_ROWDEG は残す | 同上 | 同上 |

### 2.2 残したもの (持ち主・HEAD5 の判断)

- PLUNGEDEEP の l (HEAD5)、GAP1 の u・w (既定)、CUTSEL の B = 前からある `ENOMOTO_MIP_CUTSEL_HIGHS` (HEAD5: 試作ではない)。
- PRR_SMALLER は 2026-12-23 に既定になった (GU3W)。除外の一覧から外した。=0 の道は残す。

### 2.3 fuzz (片付け 1〜5 の後、`fuzz_def.sh`、出力 `fuzz_def.out`)

1T・4T とも 15 種すべて bad 0 (tiny・highs・objint・objint2・slack・domcol・eqlit・fc・bigbound・bigm・sym1・sym2・rcbig・symrestart (種 200)・rowcost)。
slack の行の「bad 0 of 0」は台本の数え方の違いで、ログの最後の行は「1000 問、食い違い 0」。

### 2.4 fuzz (片付け 6 と、OBJPROBE の門の変更との merge の後の先端 53774834a、出力 `fuzz_def6.out`、HEAD5 の依頼)

1T・4T とも 15 種すべて bad 0 (tiny・highs・objint・objint2・slack (1000 問 食い違い 0)・domcol・eqlit・fc・bigbound・bigm・sym1・sym2・rcbig・symrestart (種 200)・rowcost)。
片付けはこれで完了。

## 3. 足された消す候補 (2026-12-23 の後、HEAD5 の依頼)

| 印 | 環境変数 | 触るファイルと関数 | 重なり | 足した人 |
|---|---|---|---|---|
| RSTQ | `ENOMOTO_MIP_RSTQ` (`h`) | solver.rs: `rstq`・`Solver::early_restart_gate`・`Solver::proto_restart_ok_nofrac`、根の発見法の後の早めの再スタートの呼び出し (`early_restart_gate($name)` を前の `proto_restart_ok(rst_fac(EARLY_RESTART_FRAC))` に戻す) | なし (RSTPREV・RR2FIX とは別の関数) | GcYE (候補 Q、型 (d) で閉じた、analysis/dynparam_20261223/rstq.md) |
| LUWARM | `ENOMOTO_MIP_LUWARM` (`1`) | lu.rs: `BalHist` と FtLu の `bal_hist` 欄 (生成での初期化も)。basis_kernel.rs: `luwarm_on`、`refac_bal_due` の LUWARM の枝 (`refac_bal_due_hist` を元の `refac_bal_due` の中身に戻す)。mip_lp.rs: LU を渡す条件の `luwarm_on() \|\| ` を消して `update_count() < ENOMOTO_T_MIP_LU_MAX_UPD` だけに戻す | なし (REFAC_BAL の既定・`refac_bal_due_secs` は残す) | H7if (候補 U、閉じた、analysis/dynparam_20261223/lpspeed.md 4.3 節) |
| ROOTLPP_SYNC | `ENOMOTO_MIP_ROOTLPP_SYNC` (`1`) | solver.rs: `rootlpp_sync`・thread_local `RLPP_SYNC_FREE`・`RlppMain` の `sync_wait`・`sync_joins` 欄、`rlpp_round` の空きコア数の固定と区切りでの join、`rlpp_finish` の止めの旗の条件と "ROOTLPP_SYNC waited" の出力、`lp_probe_cutoff` の `det` の `\|\| (tag == "ROOTLPP t" && rootlpp_sync())` | なし (既定の ROOTLPP t の道は変えない) | JJTM (揃いは上がるが待ち 10%・秒 1.03 倍で閉じた、analysis/shiftreg_20261223/sepclk/rootlpp_async.md 4・5 節。消すのは SBQUOT の次の掃除で) |

- RSTQ を消すときは、`early_restart_gate` の中の `MIP: RSTQ h` の数えのログも一緒に消してよい (道筋は変えないので、check_default は消す前後で同じ)。
- LUWARM を消しても、dyncount.rs の数え (36〜46: `nl_avg_*`・`nl_heavy_on`・`nl_bgmin_win`・`lu_warm`・`lu_upd_*`・`refac_bal`) は道筋を変えない診断なので残してよい。消すなら solver.rs・mip_lp.rs・basis_kernel.rs の数えの行も一緒に。既定の道筋は変わらないので check_default は消す前後で同じ。

### 3.1 消した記録 (SBQUOT、2026-12-24、HEAD5 の了承)

消す前の版は `56afa6693`。取り戻すときは、この版の src を見る。確かめは analysis/removeA_20261224/README.md の「関門と閉じた試作」の節。

| 印 | 閉じた記録 | 備考 |
|---|---|---|
| RSTQ | dynparam_20261223/rstq.md 7 節 | `h` の形 (割合 0.01 を見ない) を既定の道にし、印は消した |
| LUWARM | dynparam_20261223/lpspeed.md 4.3 節 | dyncount の数えは残す |
| AGEFIT | dynparam_20261223/confbudget.md 6.5 節 | 診断 AGEDIAG は残す |
| SBDEGEN | sbdegen_20261126/README.md 5 節・relps_20261127/README.md | |
| RSTROB (`ENOMOTO_T_MIP_RSTROB_BAND` も) | robust2_20261114.md | |

閉じているが、記録に「残す」とあるので残したもの: SB_ADAPT (sbadapt_20261124 6 節)、SBLPP (sblpp_20261223)、SEPALLOC (src/mip/sepalloc.rs の注)、PRBORD (probefuse_20261207 4.12 節)。
結論の文が見つからず残したもの: CUTPAR_ADAPT (worse_dual2_20261212)。
