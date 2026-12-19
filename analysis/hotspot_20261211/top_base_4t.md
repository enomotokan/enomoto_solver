
### h80x6320d (optimal, 34.9 秒, ノード 5) 上位 20 の合計 63.5%

| % | 関数 |
|---|---|
| 10.0 | `cuts::MirEval::efficacy` |
| 9.2 | `domain::Domain::analyze_multi_bumps` |
| 7.7 | `lcg::Engine::run_under` |
| 5.4 | `_core::fj::do_move` |
| 3.8 | `_core::slope_intercept_dual::solve_slope_intercept_dual_impl` |
| 3.6 | `_core::cuts::substitute` |
| 3.4 | `floor` |
| 2.6 | `_core::fj::select_variable` |
| 2.5 | `domain::Domain::propagate_impl` |
| 2.3 | `_core::cuts::lifted_flow_cover` |
| 2.2 | `__memmove_avx512_unaligned_erms` |
| 1.9 | `lu::FtLu::pair_r_u_permute_tracked` |
| 1.8 | `_core::localmip::chain_move_fast` |
| 1.4 | `lu::FtLu::solve_transpose_unit_work_sparse` |
| 1.2 | `Solver::path_aggregation_highs::separate` |
| 1.1 | `_mi_page_malloc_zero` |
| 1.0 | `_core::cuts::cmir_terms` |
| 0.9 | `domain::Domain::update_activity_mark` |
| 0.8 | `domain::Domain::propose_lower` |
| 0.8 | `_core::separation::finish_cut_impl` |

### mzzv42z (optimal, 23.1 秒, ノード 0) 上位 20 の合計 69.4%

| % | 関数 |
|---|---|
| 19.6 | `domain::Domain::propagate_impl` |
| 7.5 | `domain::Domain::update_activity_mark` |
| 6.0 | `lcg::Engine::run_under` |
| 6.0 | `_core::localmip::chain_move_fast` |
| 5.6 | `lu::FtLu::pair_r_u_permute_tracked` |
| 5.1 | `PartialOrd::lt::_core` |
| 4.2 | `_core::slope_intercept_dual::solve_slope_intercept_dual_impl` |
| 2.4 | `_core::fj::do_move` |
| 1.8 | `lu::FtLu::permute_out` |
| 1.8 | `domain::Domain::analyze_multi_bumps` |
| 1.7 | `__memmove_avx512_unaligned_erms` |
| 1.1 | `lu::FtLu::u_transpose_sweep_track_live` |
| 1.1 | `lu::FtLu::solve_transpose_unit_work_sparse` |
| 1.0 | `NtNtBa_3cmp10Part::lt::_core` |
| 0.9 | `_core::slope_intercept_dual::refresh_row` |
| 0.8 | `domain::Domain::propose_upper` |
| 0.8 | `blas_thread_server` |
| 0.8 | `_mi_page_malloc_zero` |
| 0.7 | `_core::lu::permute_btran_out_capture` |
| 0.7 | `lu::LuFactors::l_transpose_scatter_rows` |

### supportcase26 (time_limit, 60.0 秒, ノード 83634) 上位 20 の合計 58.5%

| % | 関数 |
|---|---|
| 11.7 | `Solver::propagate_cut_pool_incr` |
| 6.0 | `Solver::cutpool_prop_cut` |
| 4.6 | `domain::Domain::propagate_impl` |
| 3.4 | `Solver::apply_dual_proofs` |
| 3.0 | `lcg::Engine::run_under` |
| 2.9 | `conflict_pool::LitConflictPool::propagate_inner` |
| 2.8 | `cuts::MirEval::efficacy` |
| 2.8 | `Solver::proof_absorb` |
| 2.7 | `_core::slope_intercept_dual::solve_slope_intercept_dual_impl` |
| 2.3 | `domain::Domain::update_activity_mark` |
| 2.1 | `lu::FtLu::pair_r_u_permute_tracked` |
| 1.9 | `_mi_page_malloc_zero` |
| 1.9 | `lu::FtLu::solve_transpose_unit_work_sparse` |
| 1.8 | `lu::FtLu::permute_out` |
| 1.8 | `_core::cuts::substitute` |
| 1.6 | `__memmove_avx512_unaligned_erms` |
| 1.5 | `domain::Domain::propose_lower` |
| 1.4 | `lu::FtLu::u_solve_hyper_heap` |
| 1.3 | `mip_lp::TwoStageLp::solve_tw` |
| 1.1 | `FtLu::u_transpose_sweep_heap::MonoMinQueue` |

### 関数 × 問題 (どれかの問題で上位のもの、自身の時間 %)

| 関数 | h80x6320d | mzzv42z | supportcase26 |
|---|---|---|---|
| `domain::Domain::propagate_impl` | 2.5 | 19.6 | 4.6 |
| `Solver::propagate_cut_pool_incr` |  |  | 11.7 |
| `cuts::MirEval::efficacy` | 10.0 | 0.5 | 2.8 |
| `domain::Domain::analyze_multi_bumps` | 9.2 | 1.8 |  |
| `lcg::Engine::run_under` | 7.7 | 6.0 | 3.0 |
| `domain::Domain::update_activity_mark` | 0.9 | 7.5 | 2.3 |
| `_core::localmip::chain_move_fast` | 1.8 | 6.0 |  |
| `Solver::cutpool_prop_cut` |  |  | 6.0 |
| `lu::FtLu::pair_r_u_permute_tracked` | 1.9 | 5.6 | 2.1 |
| `_core::fj::do_move` | 5.4 | 2.4 |  |
| `PartialOrd::lt::_core` | 0.4 | 5.1 | 0.7 |
| `_core::slope_intercept_dual::solve_slope_intercept_dual_impl` | 3.8 | 4.2 | 2.7 |
| `_core::cuts::substitute` | 3.6 | 0.4 | 1.8 |
| `floor` | 3.4 | 0.6 | 0.9 |
| `Solver::apply_dual_proofs` |  |  | 3.4 |
| `conflict_pool::LitConflictPool::propagate_inner` |  |  | 2.9 |
| `Solver::proof_absorb` |  |  | 2.8 |
| `_core::fj::select_variable` | 2.6 | 0.3 |  |
| `_core::cuts::lifted_flow_cover` | 2.3 |  | 1.0 |
| `__memmove_avx512_unaligned_erms` | 2.2 | 1.7 | 1.6 |
| `_mi_page_malloc_zero` | 1.1 | 0.8 | 1.9 |
| `lu::FtLu::solve_transpose_unit_work_sparse` | 1.4 | 1.1 | 1.9 |
| `lu::FtLu::permute_out` | 0.4 | 1.8 | 1.8 |
| `domain::Domain::propose_lower` | 0.8 | 0.4 | 1.5 |
| `lu::FtLu::u_solve_hyper_heap` | 0.4 | 0.3 | 1.4 |
| `mip_lp::TwoStageLp::solve_tw` | 0.3 |  | 1.3 |
| `Solver::path_aggregation_highs::separate` | 1.2 |  | 0.8 |
| `lu::FtLu::u_transpose_sweep_track_live` | 0.4 | 1.1 |  |
| `FtLu::u_transpose_sweep_heap::MonoMinQueue` | 0.8 |  | 1.1 |
| `lu::MarkowitzState::new` |  |  | 1.0 |
| `_core::cuts::cmir_terms` | 1.0 | 0.2 | 0.8 |
| `NtNtBa_3cmp10Part::lt::_core` |  | 1.0 |  |
| `mi_free` | 0.7 | 0.3 | 1.0 |
| `_core::slope_intercept_dual::refresh_row` | 0.4 | 0.9 | 0.8 |
| `_int_malloc` | 0.4 |  | 0.9 |
| `mip_lp::TwoStageLp::solve_inner0` | 0.4 |  | 0.8 |
| `domain::Domain::propose_upper` | 0.5 | 0.8 |  |
| `mip_lp::TwoStageLp::row_activities_ref` |  |  | 0.8 |
| `lu::FtLu::new` |  |  | 0.8 |
| `Solver::pool_violated` |  |  | 0.8 |
