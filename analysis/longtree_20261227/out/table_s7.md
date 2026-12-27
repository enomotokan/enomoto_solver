# timtab1 x1: 秒 20.3 (3 回) 命令 132.8G ns/命令 0.153 L1外れ 10.40/千 L2外れ 0.82/千 ノード 10000/10000 同じ
# timtab1 q1: 秒 21.0 (3 回) 命令 148.6G ns/命令 0.141 L1外れ 8.33/千 L2外れ 0.79/千 ノード 10000/10000 同じ
# pk1 x1: 秒 26.2 (3 回) 命令 163.8G ns/命令 0.160 L1外れ 10.06/千 L2外れ 0.89/千 ノード 120000/120000 同じ
# pk1 q1: 秒 28.2 (3 回) 命令 177.8G ns/命令 0.158 L1外れ 10.46/千 L2外れ 1.27/千 ノード 120000/120000 同じ
# roll3000 x1: 秒 37.7 (3 回) 命令 275.7G ns/命令 0.137 L1外れ 13.68/千 L2外れ 1.91/千 ノード 3000/3000 同じ
# roll3000 q1: 秒 44.9 (3 回) 命令 284.6G ns/命令 0.158 L1外れ 15.20/千 L2外れ 1.87/千 ノード 3000/3000 同じ
# mas76 x1: 秒 23.1 (3 回) 命令 142.5G ns/命令 0.162 L1外れ 11.68/千 L2外れ 1.10/千 ノード 70000/70000 同じ
# mas76 q1: 秒 21.2 (3 回) 命令 126.3G ns/命令 0.168 L1外れ 12.44/千 L2外れ 1.07/千 ノード 70000/70000 同じ
# eil33-2 x1: 秒 31.2 (3 回) 命令 242.3G ns/命令 0.129 L1外れ 19.88/千 L2外れ 3.48/千 ノード 5000/5000 同じ
# eil33-2 q1: 秒 27.5 (3 回) 命令 223.8G ns/命令 0.123 L1外れ 19.40/千 L2外れ 3.86/千 ノード 5000/5000 同じ
# mc11 x1: 秒 25.0 (3 回) 命令 150.3G ns/命令 0.167 L1外れ 16.10/千 L2外れ 2.46/千 ノード 2000/2000 同じ
# mc11 q1: 秒 24.3 (3 回) 命令 151.6G ns/命令 0.161 L1外れ 17.48/千 L2外れ 2.50/千 ノード 2000/2000 同じ
# binkar10_1 x1: 秒 11.9 (3 回) 命令 86.3G ns/命令 0.138 L1外れ 14.23/千 L2外れ 1.88/千 ノード 3184/3184 同じ
# binkar10_1 q1: 秒 13.6 (3 回) 命令 94.8G ns/命令 0.144 L1外れ 16.03/千 L2外れ 2.13/千 ノード 3743/3743 同じ
# glass4 x1: 秒 43.1 (3 回) 命令 351.1G ns/命令 0.123 L1外れ 7.40/千 L2外れ 0.67/千 ノード 25000/25000 同じ
# glass4 q1: 秒 37.7 (3 回) 命令 274.5G ns/命令 0.137 L1外れ 9.36/千 L2外れ 0.90/千 ノード 25000/25000 同じ
# csched008 x1: 秒 37.6 (3 回) 命令 288.0G ns/命令 0.131 L1外れ 10.93/千 L2外れ 0.47/千 ノード 5000/5000 同じ
# csched008 q1: 秒 53.3 (3 回) 命令 417.9G ns/命令 0.128 L1外れ 11.94/千 L2外れ 0.47/千 ノード 5000/5000 同じ
# neos-4954672-berkel x1: 秒 27.6 (3 回) 命令 192.1G ns/命令 0.144 L1外れ 10.31/千 L2外れ 1.03/千 ノード 4000/4000 同じ
# neos-4954672-berkel q1: 秒 13.5 (3 回) 命令 99.3G ns/命令 0.136 L1外れ 14.18/千 L2外れ 1.22/千 ノード 4000/4000 同じ

関数 | 命令 % ×1 | 命令 % q1 | 秒 % ×1 | 秒 % q1 | ns/命令 ×1 | q1 | 比 (問題の中央値) | L2 外れ 百万 ×1 | q1 | 印
`simplex::slope_intercept_dual::solve_slope_intercept_dual_impl::<true>` | 3.3 | 3.6 | 3.6 | 3.8 | 0.156 | 0.151 | 0.94 (7) | 52.1 | 58.1 | 
`<_core::simplex::lu::FtLu>::pair_r_u_permute_tracked` | 4.0 | 4.1 | 3.7 | 3.6 | 0.130 | 0.122 | 0.93 (7) | 0.7 | 1.0 | 
`<_core::mip::domain::Domain>::update_activity_mark` | 4.5 | 4.1 | 3.3 | 3.2 | 0.096 | 0.106 | 1.08 (7) | 49.9 | 61.5 | 
`<_core::mip::domain::Domain>::propagate_impl` | 4.5 | 3.9 | 3.1 | 3.0 | 0.084 | 0.102 | 1.08 (8) | 38.0 | 44.8 | 
`<_core::mip::cuts::MirEval>::efficacy` | 1.8 | 1.5 | 2.9 | 2.4 | 0.232 | 0.247 | 0.98 (8) | 0.0 | 0.0 | 
`solver::Solver<_core::simplex::mip_lp::TwoStageLp>>::apply_dual_proofs` | 2.9 | 3.2 | 2.5 | 2.7 | 0.130 | 0.132 | 0.95 (5) | 48.7 | 53.7 | 
`mip::solver::Solver<_core::simplex::mip_lp::TwoStageLp>>::proof_absorb` | 2.8 | 3.2 | 2.3 | 2.6 | 0.127 | 0.127 | 0.97 (5) | 66.0 | 69.4 | 
`<_core::simplex::lu::FtLu>::solve_transpose_unit_work_sparse` | 2.4 | 1.4 | 2.2 | 1.4 | 0.130 | 0.137 | 0.92 (7) | 3.9 | 4.1 | 
`implex::slope_intercept_dual::solve_slope_intercept_dual_impl::<false>` | 1.4 | 1.5 | 1.7 | 1.8 | 0.167 | 0.166 | 1.06 (4) | 37.8 | 37.2 | 
`_core::mip::cuts::substitute_with` | 1.8 | 1.7 | 1.7 | 1.6 | 0.141 | 0.150 | 1.05 (7) | 3.0 | 3.4 | 
`<_core::simplex::lu::FtLu>::permute_out` | 2.6 | 2.7 | 1.6 | 1.6 | 0.091 | 0.089 | 0.95 (8) | 4.6 | 4.9 | 
`<_core::simplex::lu::MarkowitzState>::find_best_pivot` | 1.7 | 1.7 | 1.5 | 1.4 | 0.129 | 0.126 | 0.95 (6) | 0.1 | 0.1 | 
`memmove` | 1.7 | 1.8 | 1.4 | 1.4 | 0.115 | 0.114 | 0.97 (10) | 421.2 | 432.1 | 
`_core::simplex::slope_intercept_dual::refresh_row` | 1.2 | 1.3 | 1.3 | 1.4 | 0.148 | 0.152 | 0.98 (8) | 0.8 | 1.0 | 
`<_core::mip::conflict_pool::LitConflictPool>::propagate_inner` | 1.1 | 1.0 | 1.3 | 1.2 | 0.177 | 0.178 | 1.07 (6) | 57.2 | 51.4 | 
`_core::simplex::slope_intercept_dual::warm_start_basis` | 1.1 | 1.2 | 1.1 | 1.3 | 0.153 | 0.156 | 1.06 (10) | 134.3 | 147.2 | 
`_core::mip::cuts::cmir_terms` | 1.0 | 0.9 | 1.2 | 1.1 | 0.177 | 0.182 | 1.01 (9) | 2.0 | 1.9 | 
`floor` | 1.6 | 1.3 | 1.1 | 1.0 | 0.101 | 0.111 | 1.08 (6) | 0.0 | 0.0 | 
`<_core::simplex::lu::FtLu>::u_solve_hyper_heap` | 0.8 | 0.8 | 1.1 | 1.0 | 0.202 | 0.190 | 0.95 (6) | 2.5 | 2.6 | 
`_mi_page_malloc_zero` | 0.1 | 0.1 | 1.1 | 1.0 | 1.334 | 1.294 | 0.98 (10) | 40.6 | 39.8 | 
`<_core::mip::fj::Fj>::do_move` | 1.2 | 1.6 | 0.8 | 1.1 | 0.096 | 0.103 | 1.08 (3) | 0.0 | 0.0 | 
`_core::mip::cuts::snf_relaxation_with` | 1.1 | 1.0 | 0.9 | 0.9 | 0.136 | 0.140 | 1.04 (7) | 5.9 | 7.6 | 
`<_core::simplex::lu::LuFactors>::l_transpose_gather_cols` | 1.1 | 1.2 | 0.9 | 0.9 | 0.115 | 0.109 | 0.97 (7) | 0.5 | 0.5 | 
`<_core::simplex::lu::FtLu>::pair_r_u_permute` | 1.0 | 1.2 | 0.8 | 0.9 | 0.119 | 0.117 | 1.01 (4) | 0.0 | 0.1 | 
`_core::simplex::slope_intercept_dual::fast_finish` | 0.6 | 0.7 | 0.8 | 0.9 | 0.186 | 0.199 | 1.11 (9) | 40.3 | 40.1 | 
`_core::simplex::slope_intercept_dual::compute_rhs_affine` | 0.4 | 0.5 | 0.7 | 0.8 | 0.231 | 0.244 | 1.07 (6) | 46.5 | 49.1 | 
`<_core::simplex::lu::FtLu>::u_solve_into` | 0.6 | 0.6 | 0.7 | 0.8 | 0.178 | 0.171 | 0.97 (8) | 6.9 | 6.7 | 
`_core::mip::heuristics::local_search` | 0.8 | 0.3 | 0.8 | 0.4 | 0.127 | 0.140 | 1.11 (1) | 0.0 | 0.0 | 
`_core::simplex::slope_intercept_dual::price_row_prefetch` | 0.6 | 0.6 | 0.7 | 0.7 | 0.166 | 0.184 | 1.06 (5) | 10.5 | 12.8 | 
`<_core::simplex::lu::MarkowitzState>::eliminate` | 0.5 | 0.6 | 0.7 | 0.7 | 0.194 | 0.179 | 0.93 (5) | 0.4 | 0.6 | 
`<_core::simplex::slope_intercept_dual::PriceMat>::build` | 0.7 | 0.5 | 0.7 | 0.5 | 0.157 | 0.165 | 1.05 (4) | 49.7 | 30.8 | 
`<_core::simplex::lu::FtLu>::u_transpose_sweep_track_live` | 0.8 | 0.8 | 0.7 | 0.7 | 0.121 | 0.116 | 0.91 (4) | 1.2 | 1.3 | 
`_core::mip::separation::finish_cut_impl` | 0.7 | 0.7 | 0.7 | 0.7 | 0.125 | 0.136 | 1.06 (5) | 9.5 | 9.1 | 
`<_core::mip::domain::Domain>::analyze_multi_bumps::{closure#13}` | 0.8 | 0.5 | 0.7 | 0.4 | 0.106 | 0.102 | 0.96 (1) | 1.8 | 2.0 | 
`_core::mip::cuts::substitute_noised` | 0.8 | 0.7 | 0.7 | 0.6 | 0.115 | 0.125 | 1.02 (6) | 5.9 | 5.3 | 
`::Solver<_core::simplex::mip_lp::TwoStageLp>>::separate::{closure#29}>` | 0.4 | 0.4 | 0.6 | 0.7 | 0.257 | 0.266 | 1.04 (5) | 2.5 | 2.2 | 
`<_core::simplex::lu::LuFactors>::l_active_loop` | 0.6 | 0.7 | 0.6 | 0.6 | 0.163 | 0.152 | 0.96 (5) | 3.0 | 3.1 | 
`ip::solver::Solver<_core::simplex::mip_lp::TwoStageLp>>::pool_violated` | 0.7 | 0.9 | 0.5 | 0.6 | 0.108 | 0.102 | 1.14 (2) | 116.2 | 161.6 | 
`_core::simplex::slope_intercept_dual::price_row_dense` | 0.7 | 0.7 | 0.6 | 0.6 | 0.114 | 0.113 | 1.00 (2) | 3.1 | 2.9 | 
`_core::simplex::lu::permute_btran_out_capture::<true>` | 0.7 | 0.8 | 0.6 | 0.6 | 0.123 | 0.118 | 0.96 (5) | 0.3 | 0.3 | 
`<_core::mip::fj::Fj>::select_variable` | 0.6 | 0.7 | 0.5 | 0.6 | 0.117 | 0.114 | 0.97 (1) | 0.0 | 0.0 | 
`ip::solver::Solver<_core::simplex::mip_lp::TwoStageLp>>::zi_round_with` | 0.4 | 0.5 | 0.4 | 0.6 | 0.135 | 0.149 | 1.12 (4) | 40.7 | 41.7 | 
`_core::simplex::slope_intercept_dual::chuzc1_filter::<true>` | 0.8 | 0.9 | 0.5 | 0.6 | 0.087 | 0.081 | 0.96 (2) | 0.5 | 0.7 | 
`<_core::simplex::mip_lp::TwoStageLp>::nb_hint` | 0.4 | 0.5 | 0.5 | 0.5 | 0.142 | 0.145 | 1.02 (3) | 45.1 | 42.2 | 
`_int_malloc` | 0.2 | 0.2 | 0.5 | 0.5 | 0.563 | 0.573 | 0.99 (5) | 12.1 | 12.6 | 
`<_core::simplex::lu::LuFactors>::l_solve_gp_seeded` | 0.4 | 0.4 | 0.5 | 0.5 | 0.197 | 0.183 | 0.94 (3) | 1.6 | 1.8 | 
`mi_free` | 0.3 | 0.3 | 0.5 | 0.5 | 0.311 | 0.304 | 0.97 (6) | 16.0 | 15.9 | 
`<_core::simplex::lu::FtLu>::new` | 0.3 | 0.4 | 0.5 | 0.5 | 0.210 | 0.198 | 0.94 (5) | 4.8 | 4.8 | 
`solver::Solver<_core::simplex::mip_lp::TwoStageLp>>::cpp_apply_changes` | 0.4 | 0.3 | 0.5 | 0.5 | 0.223 | 0.206 | 0.99 (3) | 33.9 | 32.9 | 
`memset` | 3.1 | 3.2 | 0.5 | 0.5 | 0.023 | 0.022 | 0.94 (4) | 346.8 | 349.3 | 
`:lu::FtLu>::u_transpose_sweep_heap::<_core::simplex::lu::MonoMinQueue>` | 0.5 | 0.3 | 0.5 | 0.3 | 0.140 | 0.139 | 0.99 (1) | 0.8 | 1.1 | 
`r<_core::simplex::mip_lp::TwoStageLp>>::cutpool_prop_cut::{closure#1}>` | 0.3 | 0.5 | 0.3 | 0.5 | 0.144 | 0.132 | 0.92 (1) | 14.5 | 22.9 | 
`re::mip::solver::Solver<_core::simplex::mip_lp::TwoStageLp>>::separate` | 0.5 | 0.5 | 0.4 | 0.5 | 0.127 | 0.141 | 1.12 (3) | 12.3 | 12.4 | 
`ize, f64)>>, <_core::mip::lcg::Engine>::run_under_inner::{closure#22}>` | 0.7 | 0.6 | 0.4 | 0.5 | 0.094 | 0.114 | 1.21 (1) | 0.4 | 0.7 | 
`<_core::simplex::mip_lp::TwoStageLp>::solve_inner_std` | 0.2 | 0.2 | 0.4 | 0.5 | 0.246 | 0.287 | 1.42 (2) | 20.8 | 20.2 | 
`woStageLp>::row_activities_ref::{closure#0}::{closure#0}>>>::from_iter` | 0.4 | 0.5 | 0.4 | 0.5 | 0.124 | 0.133 | 1.16 (2) | 100.7 | 115.4 | 
`<_core::simplex::slope_intercept_dual::PriceMat>::repartition` | 0.3 | 0.3 | 0.4 | 0.4 | 0.316 | 0.309 | 0.98 (1) | 15.4 | 16.5 | 
`<_core::simplex::mip_lp::TwoStageLp>::reduced_costs_for` | 0.4 | 0.4 | 0.4 | 0.4 | 0.114 | 0.105 | 0.97 (2) | 87.9 | 90.6 | 
`ip::localmip::chain_move_fast::<_core::mip::localmip::St>::{closure#2}` | 0.2 | 0.6 | 0.2 | 0.4 | 0.113 | 0.139 | 1.32 (2) | 0.0 | 0.0 | 
`<_core::simplex::lu::LuFactors>::l_pair_active` | 0.4 | 0.5 | 0.4 | 0.4 | 0.128 | 0.123 | 0.93 (3) | 0.0 | 0.0 | 
