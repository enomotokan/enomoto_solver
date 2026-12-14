# separation.rs が触る Solver のフィールド (群ごと)

数は `self.フィールド` などの出現数 (sep = separation.rs、sol = solver.rs、他 = ほかのファイル)。型の印: Rc は Send でない。

## A LP のカット行の付帯 (LP の行と並ぶ) (16)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `cut_age` | `Vec<u32>` | 16 | 1 | 0 | solver.rs:2246 |
| `cut_ids` | `Vec<u64>` | 41 | 35 | 1 | solver.rs:2248 |
| `next_cut_id` | `u64` | 11 | 12 | 1 | solver.rs:2249 |
| `cut_norm` | `std::collections::HashMap<u64, f64>` | 5 | 0 | 0 | solver.rs:2251 |
| `merged_cuts` | `std::collections::HashSet<u64>` | 4 | 2 | 0 | solver.rs:2253 |
| `ts_cut_ids` | `std::collections::HashSet<u64>` | 7 | 1 | 0 | solver.rs:2255 |
| `local_cut_ids` | `Vec<u64>` | 4 | 0 | 0 | solver.rs:1798 |
| `dom_cut_ids` | `std::collections::HashSet<u64>` | 3 | 0 | 0 | solver.rs:1801 |
| `d2b_readd_ids` | `std::collections::HashSet<u64>` | 5 | 1 | 0 | solver.rs:2085 |
| `dcut_weak` | `std::collections::HashSet<u64>` | 3 | 1 | 0 | solver.rs:2274 |
| `root_seen_ids` | `std::collections::HashSet<u64>` | 1 | 2 | 0 | solver.rs:1598 |
| `root_dual_ids` | `std::collections::HashSet<u64>` | 1 | 1 | 0 | solver.rs:1599 |
| `row_log` | `Vec<RowEdit>` | 2 | 20 | 0 | solver.rs:2240 |
| `ts2_id0` | `u64` | 7 | 4 | 0 | solver.rs:2282 |
| `d2b_rows` | `std::collections::HashMap<u64, (Vec<(usize, f64)>, f64, f64)>` | 5 | 2 | 0 | solver.rs:2075 |
| `extra_sep_rows` | `Vec<(Vec<(usize, f64)>, f64)>` | 2 | 2 | 0 | solver.rs:2307 |

## B カットプール (19)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `cut_pool` | `Vec<(PoolCoefs, f64, f64)>` | 34 | 69 | 5 | solver.rs:2439 |
| `pool_arena` | `Vec<u32>` | 4 | 3 | 0 | solver.rs:2446 |
| `pool_age` | `Vec<u32>` | 11 | 1 | 0 | solver.rs:2726 |
| `pool_hash` | `Vec<u64>` | 5 | 2 | 0 | solver.rs:2725 |
| `cut_pool_keys` | `std::collections::HashMap<u64, usize>` | 7 | 0 | 0 | solver.rs:2721 |
| `cut_pool_nnz` | `usize` | 7 | 1 | 0 | solver.rs:2722 |
| `pool_prop` | `Vec<bool>` | 6 | 9 | 4 | solver.rs:2729 |
| `pool_u` | `Vec<f64>` | 4 | 8 | 0 | solver.rs:2731 |
| `pool_idx` | `Vec<u32>` | 6 | 9 | 0 | solver.rs:2734 |
| `pool_val` | `Vec<f64>` | 5 | 9 | 0 | solver.rs:2735 |
| `pool_start` | `Vec<u32>` | 8 | 15 | 0 | solver.rs:2736 |
| `pool_nocap` | `bool` | 4 | 9 | 0 | solver.rs:2738 |
| `lift_pool` | `Vec<usize>` | 1 | 2 | 0 | solver.rs:2741 |
| `gct_lo` | `Vec<f64>` | 4 | 0 | 0 | solver.rs:2448 |
| `gct_up` | `Vec<f64>` | 3 | 0 | 0 | solver.rs:2449 |
| `cpp` | `CutPropState` | 2 | 29 | 0 | solver.rs:2599 |
| `learned2` | `Vec<(u32, u32)>` | 6 | 6 | 0 | solver.rs:2666 |
| `learned2_u` | `Vec<f64>` | 1 | 2 | 0 | solver.rs:2670 |
| `learned2_at_build` | `usize` | 1 | 1 | 0 | solver.rs:2668 |

## C 分離器の材料 (一度作れば主に読むだけ) (21)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `clique_graph` | `Option<std::sync::Arc<super::clique::CliqueGraph>>` | 11 | 1 | 1 | solver.rs:1327 |
| `cut_clique_adj` | `std::collections::HashMap<u32, Vec<u32>>` | 5 | 0 | 0 | solver.rs:1329 |
| `lcgclq_graph` | `Option<(std::sync::Arc<super::clique::CliqueGraph>, usize)>` | 3 | 0 | 0 | solver.rs:2672 |
| `vbounds` | `Option<Rc<super::cuts::VarBounds>>` | 6 | 0 | 1 | solver.rs:2225 |
| `vbounds_impl` | `Option<Rc<super::cuts::VarBounds>>` | 3 | 0 | 0 | solver.rs:2227 |
| `vbounds_impl_tree` | `Option<Rc<super::cuts::VarBounds>>` | 3 | 0 | 0 | solver.rs:2234 |
| `vb_impl_added` | `Vec<(usize, bool, usize, f64, f64)>` | 3 | 0 | 0 | solver.rs:2230 |
| `vb_impl_rootx` | `Option<std::sync::Arc<Vec<f64>>>` | 2 | 1 | 0 | solver.rs:2231 |
| `mcf_nets` | `Option<std::rc::Rc<Vec<super::mcf::McfNetwork>>>` | 3 | 1 | 0 | solver.rs:2561 |
| `mcf_fc` | `Option<bool>` | 1 | 0 | 0 | solver.rs:2565 |
| `depdrop_aux` | `Option<std::sync::Arc<Vec<(Vec<(usize, f64)>, f64)>>>` | 2 | 3 | 0 | solver.rs:2564 |
| `sms_machines` | `Option<Vec<super::sms::Machine>>` | 4 | 0 | 0 | solver.rs:1792 |
| `ls_chains` | `Option<Vec<super::lscut::Chain>>` | 3 | 0 | 0 | solver.rs:1794 |
| `cut_int` | `Vec<bool>` | 16 | 1 | 2 | solver.rs:2433 |
| `cut_imp` | `Vec<bool>` | 3 | 0 | 2 | solver.rs:2436 |
| `cost_norm` | `f64` | 1 | 0 | 0 | solver.rs:2290 |
| `sep_rows_cache` | `Option<super::separation::SepRowsCache>` | 2 | 4 | 0 | solver.rs:1248 |
| `fc_network` | `bool` | 6 | 0 | 0 | solver.rs:1250 |
| `tree_sep_fc` | `bool` | 4 | 1 | 0 | solver.rs:1378 |
| `clique_auto` | `Option<bool>` | 19 | 0 | 0 | solver.rs:1331 |
| `clique_sig` | `Option<f64>` | 3 | 0 | 0 | solver.rs:1334 |

## D 選び方・適応の状態 (ラウンドごとに書く) (29)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `cutsel_best` | `f64` | 10 | 0 | 0 | solver.rs:2548 |
| `cutsel_factor` | `f64` | 8 | 0 | 0 | solver.rs:2549 |
| `cutpar_ad` | `(f64, f64)` | 2 | 0 | 0 | solver.rs:2551 |
| `cutpar_w` | `(f64, f64, f64)` | 3 | 0 | 0 | solver.rs:2553 |
| `zh_adapt_off` | `bool` | 2 | 0 | 0 | solver.rs:2555 |
| `sep_adapt` | `super::separation::SepAdapt` | 10 | 1 | 0 | solver.rs:1240 |
| `sl` | `super::seplearn::SepLearn` | 22 | 5 | 0 | solver.rs:1242 |
| `tab_sig` | `u8` | 7 | 2 | 0 | solver.rs:1268 |
| `tab_memo` | `std::collections::HashMap<usize, u64>` | 10 | 0 | 0 | solver.rs:2285 |
| `tab_memo_mode` | `u8` | 12 | 0 | 0 | solver.rs:2286 |
| `face_off_loop` | `bool` | 9 | 0 | 0 | solver.rs:1257 |
| `face_pts` | `Vec<Vec<f64>>` | 5 | 0 | 0 | solver.rs:1255 |
| `sep_pass` | `usize` | 5 | 0 | 0 | solver.rs:1244 |
| `sep_last_gain` | `f64` | 5 | 0 | 0 | solver.rs:1246 |
| `path_offset` | `usize` | 2 | 0 | 0 | solver.rs:2557 |
| `lasso_round` | `bool` | 4 | 1 | 0 | solver.rs:2559 |
| `hcm_auto` | `bool` | 2 | 4 | 0 | solver.rs:2601 |
| `nc_rdec` | `u8` | 6 | 1 | 0 | solver.rs:1390 |
| `nc_path_forced` | `bool` | 4 | 2 | 0 | solver.rs:1380 |
| `nc_root_fp` | `std::collections::HashMap<u64, bool>` | 2 | 0 | 0 | solver.rs:1386 |
| `confcut_fp` | `std::collections::HashMap<u64, bool>` | 8 | 0 | 0 | solver.rs:2189 |
| `localcut_gfp` | `std::collections::HashSet<u64>` | 2 | 0 | 0 | solver.rs:1805 |
| `sep_local` | `bool` | 6 | 0 | 0 | solver.rs:1796 |
| `sep_act_override` | `Option<Vec<f64>>` | 3 | 0 | 0 | solver.rs:1262 |
| `path_collect` | `Option<Vec<Vec<(usize, f64)>>>` | 3 | 0 | 0 | solver.rs:1229 |
| `dom_ready` | `u8` | 3 | 0 | 0 | solver.rs:1803 |
| `last_cut_lp_secs` | `f64` | 7 | 0 | 0 | solver.rs:1270 |
| `cut_cont` | `Option<(u64, usize, f64)>` | 11 | 8 | 0 | solver.rs:1235 |
| `cut_cont_p2` | `usize` | 1 | 2 | 0 | solver.rs:1238 |

## E 手間・数え・診断 (28)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `tab_calls` | `u64` | 7 | 0 | 0 | solver.rs:1264 |
| `tab_tries` | `u64` | 7 | 0 | 0 | solver.rs:1265 |
| `tab_memo_stats` | `(u64, u64)` | 11 | 0 | 0 | solver.rs:2288 |
| `face_secs` | `f64` | 8 | 0 | 0 | solver.rs:1252 |
| `face_used` | `usize` | 8 | 0 | 0 | solver.rs:1253 |
| `face_ticks` | `f64` | 3 | 0 | 0 | solver.rs:1259 |
| `sep_par_cpu` | `f64` | 9 | 0 | 0 | solver.rs:1227 |
| `gct_st` | `[u64; 8]` | 12 | 0 | 0 | solver.rs:2465 |
| `confcut_stats` | `[u64; 10]` | 6 | 4 | 0 | solver.rs:2187 |
| `nc_path_stats` | `[u64; 4]` | 1 | 1 | 0 | solver.rs:1384 |
| `nc_root_cnt` | `[u64; 2]` | 6 | 2 | 0 | solver.rs:1388 |
| `localcut_stats` | `[u64; 5]` | 5 | 1 | 0 | solver.rs:1807 |
| `d2_stats` | `[u64; 8]` | 4 | 6 | 0 | solver.rs:2078 |
| `d2b_adapt` | `[u64; 7]` | 1 | 5 | 0 | solver.rs:2083 |
| `tsd` | `[u64; 6]` | 4 | 9 | 0 | solver.rs:2260 |
| `tdd` | `Option<Box<super::treedepth::TdDiag>>` | 2 | 9 | 0 | solver.rs:2264 |
| `dcd` | `[f64; 10]` | 2 | 11 | 0 | solver.rs:2268 |
| `dcut_stats` | `[u64; 4]` | 2 | 3 | 0 | solver.rs:2276 |
| `dcut_last_nnz` | `f64` | 1 | 1 | 0 | solver.rs:2270 |
| `poolsel_stats` | `[u64; 6]` | 3 | 9 | 0 | solver.rs:1469 |
| `tc_pool_add` | `[u64; 4]` | 2 | 1 | 0 | solver.rs:1630 |
| `tc_pool_born` | `std::collections::HashMap<u64, (u64, u32, u32)>` | 1 | 1 | 0 | solver.rs:1629 |
| `nra_age_tick` | `u64` | 1 | 3 | 0 | solver.rs:1514 |
| `nca_cut_nnz` | `Option<f64>` | 2 | 9 | 0 | solver.rs:1529 |
| `intvub_dumped` | `bool` | 2 | 0 | 0 | solver.rs:2236 |
| `debug_x_done` | `bool` | 2 | 0 | 0 | solver.rs:2566 |
| `bg_cut_rounds` | `usize` | 1 | 2 | 0 | solver.rs:1231 |
| `confcut_node_added` | `bool` | 1 | 2 | 0 | solver.rs:2191 |

## F 根の流れ・再スタートの判定 (Solver に残す) (17)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `early_restart` | `bool` | 4 | 13 | 0 | solver.rs:1562 |
| `er_at` | `Option<Instant>` | 2 | 5 | 0 | solver.rs:1564 |
| `l63_cut_left` | `bool` | 2 | 2 | 0 | solver.rs:1566 |
| `rr2_m_left` | `bool` | 1 | 2 | 0 | solver.rs:1568 |
| `rr2_m_off` | `bool` | 1 | 1 | 0 | solver.rs:1570 |
| `rr_hist` | `Option<Vec<(u64, f64)>>` | 1 | 2 | 0 | solver.rs:2595 |
| `rr_signal` | `Option<std::sync::Arc<CutJob>>` | 1 | 2 | 0 | solver.rs:2597 |
| `root_cut_lb` | `f64` | 6 | 9 | 1 | solver.rs:2205 |
| `root_lp_iters` | `u64` | 4 | 25 | 2 | solver.rs:1747 |
| `root_lp_secs` | `f64` | 19 | 36 | 3 | solver.rs:1777 |
| `root_lp_ticks` | `f64` | 5 | 6 | 1 | solver.rs:1779 |
| `bigmcyc_in_root` | `bool` | 3 | 0 | 0 | solver.rs:1222 |
| `cpu0` | `f64` | 1 | 0 | 0 | solver.rs:1224 |
| `noinc_rens_done` | `bool` | 2 | 0 | 2 | solver.rs:1663 |
| `importing` | `bool` | 5 | 16 | 0 | solver.rs:2368 |
| `know_imp_u` | `Option<f64>` | 1 | 14 | 0 | solver.rs:2674 |
| `lzp` | `super::lazyprobe::LazyProbeState` | 2 | 0 | 22 | solver.rs:2616 |

## G Solver 全体で共有 (Solver に残し、文脈として借りる) (17)

| フィールド | 型 | sep | sol | 他 | 定義の行 |
|---|---|---|---|---|---|
| `p` | `&'a MipProblem` | 100 | 853 | 282 | solver.rs:1206 |
| `params` | `MipParams` | 414 | 1246 | 251 | solver.rs:1207 |
| `dom` | `Domain` | 45 | 1094 | 527 | solver.rs:1208 |
| `lp` | `L` | 351 | 979 | 209 | solver.rs:1209 |
| `queue` | `NodeQueue` | 4 | 162 | 12 | solver.rs:1210 |
| `incumbent` | `Option<(f64, Vec<f64>)>` | 16 | 348 | 78 | solver.rs:1212 |
| `start` | `Instant` | 17 | 256 | 63 | solver.rs:1220 |
| `deadline` | `Option<Instant>` | 28 | 100 | 26 | solver.rs:1281 |
| `nodes` | `u64` | 6 | 233 | 135 | solver.rs:1282 |
| `sb_iters` | `u64` | 1 | 29 | 1 | solver.rs:1284 |
| `rng` | `u64` | 5 | 37 | 66 | solver.rs:1342 |
| `watch` | `Option<(f64, f64)>` | 1 | 35 | 5 | solver.rs:2303 |
| `snap` | `Option<std::sync::Arc<TreeSnapshot>>` | 40 | 228 | 25 | solver.rs:2311 |
| `pool` | `Option<std::sync::Arc<WorkPool>>` | 6 | 132 | 48 | solver.rs:2322 |
| `pool_tid` | `u32` | 3 | 236 | 18 | solver.rs:2361 |
| `dbg_on` | `bool` | 3 | 44 | 0 | solver.rs:2376 |
| `parallel_submips` | `bool` | 3 | 16 | 29 | solver.rs:1697 |

