| 関数 | 平均 % | app1-1 | ex9 | mzzv42z | neos-1122047 | neos-1582420 | neos-3046615-murg | neos-827175 | neos859080 | nursesched-sprint02 | rmatr100-p10 | seymour1 | supportcase26 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 合計 (G 命令) | | 272.8 | 106.6 | 161.1 | 62.8 | 153.6 | 28.1 | 46.8 | 52.8 | 236.4 | 94.9 | 251.2 | 217.0 |
| `<mip::domain::Domain>::propagate_impl` | 12.8 | 1.0 | 53.2 | 17.4 | 7.7 | 4.3 | 20.7 | 4.4 | 0.5 | 3.1 | 1.0 | 0.0 | 40.7 |
| `<mip::domain::Domain>::update_activity_mark` | 6.0 | 1.3 | 15.9 | 10.4 | 5.0 | 2.0 | 12.6 | 4.3 | 0.3 | 4.2 | 0.6 | 0.0 | 15.1 |
| `<mip::fj::Fj>::do_move` | 4.7 | 0.3 | 0.0 | 3.8 | 4.4 | 0.6 | 0.2 | 10.9 | 22.2 | 11.6 | 0.4 | 1.5 | 0.0 |
| `<simplex::lu::FtLu>::permute_out` | 3.0 | 4.7 | 0.0 | 2.8 | 0.0 | 3.3 | 2.4 | 0.7 | 0.1 | 1.2 | 12.6 | 6.9 | 0.7 |
| `simplex::slope_intercept_dual::solve_slope_intercept_dual_impl::<true>` | 3.0 | 3.0 | 0.0 | 2.6 | 0.0 | 5.2 | 0.0 | 0.6 | 0.0 | 1.5 | 12.0 | 10.0 | 0.7 |
| `<simplex::lu::FtLu>::pair_r_u_permute_tracked` | 2.9 | 2.9 | 0.0 | 3.6 | 0.0 | 5.5 | 0.0 | 0.5 | 0.0 | 2.1 | 7.5 | 11.7 | 1.0 |
| `Solver::path_aggregation::<Solver::separate::{closure#29}>` | 2.8 | 32.8 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.1 | 0.0 | 0.5 | 0.4 |
| `__memset_avx2_unaligned_erms` | 2.3 | 4.8 | 0.2 | 2.5 | 1.7 | 2.7 | 1.3 | 2.2 | 0.1 | 1.6 | 6.8 | 2.7 | 0.8 |
| `<mip::localmip::St>::s{closure#1}` | 1.9 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 22.7 | 0.0 | 0.0 | 0.0 | 0.0 |
| `__memcpy_avx_unaligned_erms` | 1.8 | 2.5 | 0.5 | 1.5 | 3.2 | 1.7 | 0.9 | 3.8 | 0.2 | 1.8 | 2.9 | 2.8 | 0.3 |
| `mip::separation::finish_cut_impl` | 1.7 | 0.1 | 0.0 | 0.8 | 0.0 | 10.5 | 0.4 | 0.6 | 0.0 | 7.0 | 0.0 | 0.4 | 0.1 |
| `mip::cuts::substitute_with` | 1.7 | 5.6 | 0.0 | 0.4 | 0.0 | 2.3 | 0.5 | 0.3 | 0.0 | 1.9 | 0.1 | 7.3 | 1.5 |
| `<mip::domain::Domain>::propagate_row::{closure#2}` | 1.3 | 0.1 | 1.1 | 0.6 | 0.6 | 0.4 | 2.7 | 0.3 | 0.0 | 0.1 | 0.2 | 0.0 | 9.9 |
| `Solver::separate` | 1.2 | 0.5 | 0.0 | 1.1 | 0.0 | 6.1 | 0.5 | 0.8 | 0.0 | 4.3 | 0.1 | 0.3 | 0.2 |
| `simplex::slope_intercept_dual::refresh_row` | 1.1 | 0.9 | 0.0 | 0.5 | 0.0 | 1.1 | 0.9 | 0.1 | 0.0 | 0.4 | 4.9 | 3.9 | 0.2 |
| `<simplex::lu::FtLu>::solve_transpose_unit_work_sparse` | 1.1 | 1.0 | 0.0 | 0.8 | 0.3 | 2.6 | 0.2 | 1.6 | 0.0 | 0.8 | 2.8 | 2.3 | 0.5 |
| `mip::heuristics::local_search` | 1.1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 12.8 | 0.0 | 0.0 | 0.0 | 0.0 |
| `floor` | 1.0 | 1.0 | 0.1 | 0.5 | 0.4 | 2.5 | 0.7 | 0.3 | 0.6 | 2.2 | 0.0 | 1.5 | 2.3 |
| `mip::cuts::cmir_terms` | 1.0 | 2.2 | 0.0 | 0.4 | 0.0 | 3.1 | 0.8 | 0.5 | 0.0 | 2.2 | 0.1 | 1.0 | 1.2 |
| `<mip::domain::Domain>::propose_lower` | 1.0 | 0.0 | 0.0 | 0.0 | 0.1 | 0.0 | 1.0 | 0.1 | 0.0 | 0.0 | 0.0 | 0.0 | 10.2 |
| `<simplex::lu::FtLu>::u_transpose_sweep_track_live` | 0.9 | 0.0 | 0.0 | 1.3 | 0.0 | 1.5 | 0.0 | 0.1 | 0.0 | 0.4 | 3.7 | 3.5 | 0.2 |
| `presolve::propagate::propagate_split::<presolve::propagate::PassLimit>` | 0.9 | 0.0 | 0.4 | 0.1 | 8.7 | 0.0 | 0.0 | 1.1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `<mip::cuts::MirEval>::efficacy` | 0.8 | 1.8 | 0.0 | 0.2 | 0.0 | 1.4 | 0.7 | 0.2 | 0.0 | 1.3 | 0.0 | 1.6 | 3.0 |
| `<mip::fj::Fj>::select_variable` | 0.8 | 0.0 | 0.0 | 0.3 | 1.5 | 0.2 | 0.2 | 0.8 | 4.0 | 2.0 | 0.3 | 0.4 | 0.0 |
| `mip::cuts::substitute_noised` | 0.8 | 1.2 | 0.0 | 0.5 | 0.0 | 3.0 | 0.5 | 0.5 | 0.0 | 2.5 | 0.0 | 0.4 | 0.6 |
| `<mip::fj::Fj>::reset_moves` | 0.7 | 0.1 | 0.0 | 0.6 | 2.0 | 0.1 | 0.1 | 0.6 | 3.4 | 0.3 | 0.3 | 0.7 | 0.0 |
| `simplex::lu::permute_btran_out_capture::<true>` | 0.7 | 0.0 | 0.0 | 0.9 | 0.0 | 1.1 | 0.7 | 0.1 | 0.0 | 0.3 | 2.9 | 2.0 | 0.1 |
| `<simplex::DseState>::update_after_pivot` | 0.7 | 0.4 | 0.0 | 0.3 | 0.0 | 0.8 | 0.6 | 0.0 | 0.0 | 0.3 | 3.8 | 1.6 | 0.1 |
| `<simplex::lu::EtaFile>::push_scaled_dense` | 0.6 | 0.1 | 0.0 | 0.1 | 0.0 | 0.5 | 1.4 | 0.0 | 0.0 | 0.2 | 2.7 | 1.9 | 0.1 |
| `mip::symmetry::row_hash` | 0.5 | 0.0 | 0.1 | 0.0 | 0.0 | 0.0 | 0.0 | 6.4 | 0.0 | 0.1 | 0.0 | 0.0 | 0.0 |
| `__tls_get_addr` | 0.5 | 0.8 | 0.5 | 0.5 | 2.3 | 0.2 | 0.6 | 0.5 | 0.2 | 0.2 | 0.2 | 0.2 | 0.4 |
| `<simplex::InfeasibleRows>::set` | 0.5 | 0.4 | 0.0 | 0.2 | 0.0 | 0.6 | 0.5 | 0.0 | 0.0 | 0.2 | 2.5 | 1.9 | 0.1 |
| `mip::cuts::snf_relaxation_with` | 0.5 | 3.4 | 0.0 | 0.0 | 0.0 | 0.1 | 0.1 | 0.0 | 0.0 | 0.0 | 0.0 | 2.1 | 0.4 |
| `<simplex::lu::MarkowitzState>::find_best_pivot` | 0.5 | 0.0 | 0.0 | 0.9 | 0.0 | 1.2 | 0.2 | 2.9 | 0.0 | 0.4 | 0.3 | 0.2 | 0.0 |
| `<simplex::lu::LuFactors>::l_solve_gp_seeded` | 0.5 | 0.2 | 0.0 | 0.2 | 0.0 | 0.1 | 0.3 | 0.2 | 0.0 | 0.0 | 3.3 | 1.6 | 0.2 |
| `<mip::domain::Domain>::analyze_multi_bumps::{closure#13}` | 0.5 | 0.0 | 0.2 | 0.3 | 0.1 | 0.1 | 0.2 | 0.4 | 0.2 | 4.5 | 0.0 | 0.0 | 0.0 |
| `presolve::propagate::extract_bounds` | 0.5 | 0.0 | 0.1 | 0.0 | 5.6 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| `simplex::slope_intercept_dual::chuzc1_filter::<true>` | 0.5 | 0.0 | 0.0 | 0.3 | 0.0 | 2.6 | 0.0 | 0.3 | 0.0 | 0.9 | 0.7 | 0.8 | 0.0 |
| `mip::localmip::chain_move_fast::<mip::localmip::St>::{closure#2}` | 0.4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.1 | 0.0 | 5.3 | 0.0 | 0.0 | 0.0 | 0.0 |
| `<mip::domain::Domain>::set_bound` | 0.4 | 0.0 | 0.8 | 1.7 | 0.1 | 0.1 | 0.8 | 0.7 | 0.0 | 0.4 | 0.1 | 0.0 | 0.5 |
| `<mip::conflict_pool::LitConflictPool>::propagate_inner` | 0.4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 5.0 | 0.0 | 0.1 | 0.0 | 0.0 | 0.0 | 0.0 |
| `<mip::domain::Domain>::analyze_multi_bumps::{closure#5}` | 0.4 | 0.0 | 0.0 | 0.4 | 0.0 | 0.0 | 0.0 | 0.1 | 0.0 | 4.6 | 0.0 | 0.0 | 0.0 |
| `<mip::problem::MipProblem>::is_feasible` | 0.4 | 0.0 | 0.1 | 4.3 | 0.1 | 0.0 | 0.0 | 0.1 | 0.0 | 0.1 | 0.0 | 0.0 | 0.0 |
| `<mip::symmetry::Part>::refine` | 0.4 | 0.0 | 3.5 | 0.1 | 0.3 | 0.0 | 0.0 | 0.6 | 0.0 | 0.2 | 0.1 | 0.0 | 0.0 |
| `<mip::domain::Domain>::tighten_le_row::<iter::adapters::copied::Copied<slice::iter::Iter<(usize, f64)>>, <mip:` | 0.4 | 1.0 | 0.0 | 0.2 | 0.0 | 0.1 | 0.0 | 0.0 | 2.4 | 1.0 | 0.0 | 0.0 | 0.0 |
