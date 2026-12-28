| 関数 | 平均 % | gen-ip002 | gen-ip054 | mas74 | mas76 | mik-250-20-75-4 | neos5 | pk1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 合計 (G 命令) | | 42.6 | 39.8 | 35.1 | 34.2 | 32.2 | 23.3 | 30.2 |
| `Solver::apply_dual_proofs` | 8.3 | 14.1 | 17.2 | 9.5 | 8.6 | 2.7 | 1.3 | 4.6 |
| `<mip::conflict_pool::LitConflictPool>::propagate_inner` | 7.6 | 18.2 | 20.0 | 2.7 | 1.1 | 3.6 | 2.0 | 5.3 |
| `<mip::domain::Domain>::update_activity_mark` | 7.2 | 15.5 | 9.8 | 8.1 | 6.4 | 2.2 | 3.3 | 4.9 |
| `Solver::proof_absorb` | 4.8 | 2.9 | 3.0 | 9.4 | 10.8 | 2.1 | 0.7 | 5.0 |
| `<simplex::lu::FtLu>::pair_r_u_permute` | 4.0 | 1.9 | 1.5 | 2.9 | 3.0 | 3.6 | 9.7 | 5.6 |
| `simplex::slope_intercept_dual::solve_slope_intercept_dual_impl::<false>` | 3.4 | 1.8 | 1.9 | 3.7 | 3.3 | 3.1 | 5.5 | 4.8 |
| `<mip::cuts::MirEval>::efficacy` | 3.0 | 2.0 | 3.7 | 2.6 | 2.9 | 1.8 | 2.7 | 5.6 |
| `<mip::domain::Domain>::propagate_impl` | 2.7 | 3.8 | 3.1 | 1.9 | 5.5 | 2.0 | 0.6 | 1.9 |
| `floor` | 2.6 | 1.7 | 2.9 | 2.4 | 2.6 | 1.4 | 2.4 | 4.8 |
| `<mip::domain::Domain>::tighten_le_row::<iter::adapters::map::Map<iter::adapters::zip::Zip<slice::iter::Iter<u3` | 2.6 | 3.4 | 0.0 | 0.0 | 0.0 | 14.4 | 0.0 | 0.0 |
| `<simplex::lu::LuFactors>::l_transpose_gather_cols` | 1.5 | 1.1 | 0.5 | 1.7 | 1.8 | 0.3 | 3.9 | 1.3 |
| `mip::cuts::cmir_terms` | 1.3 | 0.6 | 1.4 | 1.1 | 1.2 | 1.1 | 1.7 | 1.8 |
| `<simplex::lu::FtLu>::solve_transpose_unit_work` | 1.2 | 0.7 | 0.5 | 1.2 | 1.0 | 0.6 | 2.5 | 2.0 |
| `mip::cuts::substitute_with` | 1.1 | 0.3 | 0.5 | 0.7 | 0.7 | 1.7 | 1.8 | 2.1 |
| `simplex::slope_intercept_dual::warm_start_basis` | 1.1 | 0.5 | 0.4 | 1.5 | 1.1 | 2.0 | 0.9 | 0.9 |
| `__memcpy_avx_unaligned_erms` | 1.0 | 0.7 | 0.8 | 0.9 | 1.0 | 0.9 | 2.0 | 1.1 |
| `mip::separation::finish_cut_impl` | 1.0 | 0.4 | 0.7 | 1.1 | 1.1 | 2.3 | 0.7 | 0.5 |
| `<simplex::lu::FtLu>::u_transpose_sweep_track` | 1.0 | 0.4 | 0.4 | 0.7 | 0.8 | 0.9 | 2.3 | 1.2 |
| `mip::cuts::substitute_noised` | 1.0 | 0.4 | 0.6 | 1.1 | 1.0 | 0.6 | 1.7 | 1.4 |
| `mip::cuts::snf_relaxation_with` | 1.0 | 0.3 | 0.5 | 0.8 | 0.8 | 1.4 | 1.6 | 1.4 |
| `<simplex::lu::FtLu>::permute_out` | 0.9 | 0.4 | 0.5 | 0.6 | 0.6 | 1.5 | 1.5 | 1.2 |
| `Solver::zi_round_with` | 0.8 | 0.8 | 0.6 | 1.2 | 1.0 | 0.4 | 1.1 | 0.7 |
| `<simplex::slope_intercept_dual::PriceMat>::build` | 0.8 | 0.2 | 0.4 | 1.2 | 1.3 | 1.4 | 0.7 | 0.3 |
| `<vec::Vec<f64> as vec::spec_from_iter_nested::SpecFromIterNested<f64, iter::adapters::map::Map<slice::iter::It` | 0.7 | 0.4 | 0.3 | 1.1 | 1.0 | 0.9 | 0.9 | 0.5 |
| `<simplex::lu::LuFactors>::l_active_loop` | 0.7 | 0.7 | 0.3 | 0.8 | 0.8 | 0.2 | 1.2 | 0.9 |
| `<simplex::mip_lp::TwoStageLp>::reduced_costs_for` | 0.7 | 0.5 | 0.2 | 1.1 | 0.9 | 0.5 | 0.6 | 0.7 |
| `__tls_get_addr` | 0.6 | 0.6 | 0.8 | 0.6 | 0.6 | 0.6 | 0.6 | 0.7 |
| `<simplex::lu::LuFactors>::l_pair_active` | 0.6 | 0.4 | 0.1 | 1.0 | 0.9 | 0.1 | 1.9 | 0.2 |
| `<mip::problem::MipProblem>::is_feasible` | 0.6 | 0.3 | 0.2 | 0.0 | 0.0 | 1.6 | 2.0 | 0.0 |
| `<simplex::lu::FtLu>::u_solve_into` | 0.6 | 0.4 | 0.4 | 0.4 | 0.5 | 0.6 | 1.0 | 0.8 |
| `<hash::sip::Hasher<hash::sip::Sip13Rounds> as hash::Hasher>::write` | 0.6 | 0.5 | 0.3 | 0.9 | 0.8 | 0.8 | 0.2 | 0.4 |
| `<simplex::lu::RowOwners>::push` | 0.6 | 0.3 | 0.4 | 0.6 | 0.6 | 0.3 | 1.1 | 0.6 |
| `simplex::slope_intercept_dual::fast_finish` | 0.5 | 0.3 | 0.3 | 0.8 | 0.5 | 1.0 | 0.3 | 0.5 |
| `<mip::fj::Fj>::do_move` | 0.5 | 0.4 | 0.2 | 0.3 | 0.4 | 1.6 | 0.5 | 0.3 |
| `<simplex::lu::EtaFile>::push_scaled_dense` | 0.5 | 0.2 | 0.3 | 0.3 | 0.3 | 1.0 | 0.9 | 0.7 |
| `__memset_avx2_unaligned_erms` | 0.5 | 0.2 | 0.3 | 0.5 | 0.5 | 1.1 | 0.6 | 0.4 |
| `mi_free` | 0.5 | 0.5 | 0.6 | 0.5 | 0.5 | 0.4 | 0.5 | 0.5 |
| `simplex::slope_intercept_dual::refresh_row` | 0.5 | 0.2 | 0.2 | 0.4 | 0.4 | 0.5 | 1.1 | 0.7 |
| `<simplex::lu::FtLu>::ftran_through_l_and_r_into` | 0.4 | 0.4 | 0.4 | 0.5 | 0.4 | 0.3 | 0.6 | 0.5 |
| `Solver::path_aggregation::<Solver::separate::{closure#29}>` | 0.4 | 0.0 | 0.1 | 0.3 | 0.2 | 1.1 | 0.9 | 0.5 |
| `_mi_theap_realloc_zero` | 0.4 | 0.4 | 0.5 | 0.4 | 0.4 | 0.3 | 0.5 | 0.5 |
| `Solver::pool_violated` | 0.4 | 0.0 | 0.0 | 1.3 | 1.0 | 0.2 | 0.1 | 0.3 |
| `Solver::separate` | 0.4 | 0.3 | 0.5 | 0.3 | 0.3 | 0.7 | 0.5 | 0.3 |
| `<simplex::lu::LuFactors>::l_solve_gp_seeded` | 0.4 | 0.3 | 0.1 | 0.3 | 0.4 | 0.1 | 0.5 | 1.1 |
| `simplex::lu::factorize_bordered` | 0.4 | 0.2 | 0.6 | 0.1 | 0.3 | 0.4 | 0.9 | 0.3 |
| `<simplex::lu::FtLu>::u_transpose_sweep` | 0.4 | 0.3 | 0.3 | 0.3 | 0.4 | 0.6 | 0.7 | 0.3 |
| `<raw_vec::RawVecInner>::finish_grow` | 0.4 | 0.3 | 0.5 | 0.4 | 0.4 | 0.3 | 0.4 | 0.5 |
| `<simplex::slope_intercept_dual::PriceMat>::repartition` | 0.4 | 0.3 | 0.2 | 0.6 | 0.5 | 0.3 | 0.4 | 0.4 |
| `simplex::slope_intercept_dual::chuzc1_filter::<false>` | 0.4 | 0.2 | 0.1 | 0.6 | 0.4 | 0.2 | 0.5 | 0.7 |
| `mip::cmirdelta::lll_multipliers` | 0.4 | 0.1 | 0.2 | 0.9 | 1.0 | 0.0 | 0.0 | 0.4 |
| `<mip::domain::Domain>::set_bound` | 0.4 | 0.6 | 0.5 | 0.4 | 0.3 | 0.4 | 0.1 | 0.3 |
| `<mip::pseudocost::Pseudocost>::hybrid_x` | 0.3 | 0.3 | 0.3 | 0.4 | 0.4 | 0.3 | 0.3 | 0.4 |
| `Solver::cpp_apply_changes` | 0.3 | 0.5 | 0.0 | 0.5 | 0.3 | 1.0 | 0.1 | 0.0 |
| `<mip::domain::Domain>::tighten_le_row::<iter::adapters::copied::Copied<slice::iter::Iter<(usize, f64)>>, Solve` | 0.3 | 0.2 | 0.3 | 0.8 | 0.5 | 0.3 | 0.3 | 0.0 |
| `<simplex::lu::RowOwners>::remove_slot` | 0.3 | 0.2 | 0.2 | 0.4 | 0.4 | 0.1 | 0.8 | 0.3 |
| `<simplex::mip_lp::TwoStageLp>::nb_hint` | 0.3 | 0.2 | 0.2 | 0.4 | 0.3 | 0.7 | 0.3 | 0.3 |
| `<simplex::lu::FtLu>::btran_tail` | 0.3 | 0.3 | 0.2 | 0.3 | 0.3 | 0.2 | 0.5 | 0.4 |
| `<std::thread::local::LocalKey<cell::RefCell<vec::Vec<u8>>>>::with::<mip::cuts::snf_relaxation::{closure#0}, op` | 0.3 | 0.1 | 0.1 | 0.3 | 0.3 | 0.4 | 0.5 | 0.6 |
| `mip::cuts::base_rhs_noise` | 0.3 | 0.1 | 0.2 | 0.3 | 0.2 | 0.4 | 0.5 | 0.5 |
| `<simplex::lu::FtLu>::triple_r_u_permute` | 0.3 | 0.1 | 0.1 | 0.5 | 0.4 | 0.1 | 1.0 | 0.1 |
| `Solver::path_aggregation_highs::<Solver::separate::{closure#29}>` | 0.3 | 0.1 | 0.3 | 0.3 | 0.3 | 0.5 | 0.3 | 0.6 |
| `<simplex::mip_lp::TwoStageLp>::build_std` | 0.3 | 0.1 | 0.2 | 0.4 | 0.5 | 0.6 | 0.3 | 0.1 |
| `simplex::slope_intercept_dual::compute_rhs_affine` | 0.3 | 0.2 | 0.2 | 0.5 | 0.3 | 0.5 | 0.2 | 0.4 |
| `<simplex::lu::FtLu>::commit_update` | 0.3 | 0.2 | 0.2 | 0.4 | 0.4 | 0.1 | 0.6 | 0.4 |
| `round` | 0.3 | 0.1 | 0.2 | 0.4 | 0.5 | 0.5 | 0.3 | 0.2 |
| `__ieee754_pow_fma` | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 | 0.3 |
| `<mip::domain::Domain>::propagate_row::{closure#2}` | 0.3 | 0.1 | 0.1 | 0.3 | 1.4 | 0.0 | 0.0 | 0.1 |
| `<mip::domain::Domain>::propose_lower` | 0.3 | 0.0 | 0.0 | 0.4 | 1.6 | 0.0 | 0.0 | 0.1 |
| `simplex::lu::permute_btran_out_capture::<true>` | 0.3 | 0.1 | 0.1 | 0.2 | 0.2 | 0.5 | 0.5 | 0.4 |
| `<simplex::lu::FtLu>::new` | 0.3 | 0.2 | 0.3 | 0.2 | 0.2 | 0.3 | 0.6 | 0.2 |
| `simplex::slope_intercept_dual::price_row_dense` | 0.3 | 0.1 | 0.0 | 0.6 | 0.4 | 0.0 | 0.3 | 0.5 |
| `<mip::domain::Domain>::analyze_multi_bumps::{closure#13}` | 0.3 | 0.4 | 0.3 | 0.2 | 0.1 | 0.6 | 0.1 | 0.3 |
| `<simplex::DseState>::update_after_pivot` | 0.3 | 0.1 | 0.2 | 0.2 | 0.2 | 0.3 | 0.5 | 0.4 |
| `mi_theap_malloc_aligned` | 0.3 | 0.2 | 0.4 | 0.2 | 0.3 | 0.2 | 0.2 | 0.3 |
| `mip::cuts::generate_cuts_impl` | 0.2 | 0.1 | 0.3 | 0.2 | 0.1 | 0.3 | 0.4 | 0.3 |
| `<simplex::InfeasibleRows>::set` | 0.2 | 0.1 | 0.1 | 0.2 | 0.2 | 0.3 | 0.5 | 0.3 |
| `_mi_page_malloc_zero` | 0.2 | 0.2 | 0.3 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |
| `<fixhash::DetState as hash::BuildHasher>::hash_one::<&(usize, bool)>` | 0.2 | 0.4 | 0.2 | 0.4 | 0.2 | 0.2 | 0.1 | 0.2 |
| `simplex::slope_intercept_dual::warm_lu_matches` | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.3 | 0.4 | 0.2 |
| `<sparse::CsrMat>::to_csc` | 0.2 | 0.1 | 0.1 | 0.3 | 0.3 | 0.4 | 0.2 | 0.1 |
| `simplex::slope_intercept_dual::solve_slope_intercept_dual_impl::<false>::{closure#76}` | 0.2 | 0.1 | 0.1 | 0.4 | 0.2 | 0.4 | 0.2 | 0.1 |
| `mi_realloc_aligned` | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.1 | 0.2 | 0.3 |
| `<simplex::mip_lp::TwoStageLp>::compute_basis` | 0.2 | 0.1 | 0.1 | 0.3 | 0.2 | 0.2 | 0.2 | 0.3 |
| `<mip::domain::Domain>::tighten_le_row::<iter::adapters::copied::Copied<slice::iter::Iter<(usize, f64)>>, <mip:` | 0.2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.6 | 0.8 | 0.0 |
| `mi_malloc_aligned` | 0.2 | 0.2 | 0.3 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |
| `ceil` | 0.2 | 0.1 | 0.0 | 0.2 | 0.8 | 0.0 | 0.0 | 0.0 |
| `mip::separation::base_amax` | 0.2 | 0.0 | 0.1 | 0.2 | 0.1 | 0.2 | 0.3 | 0.3 |
| `Solver::propagate_cut_pool_timed` | 0.2 | 0.3 | 0.0 | 0.1 | 0.1 | 0.7 | 0.0 | 0.0 |
| `<simplex::mip_lp::TwoStageLp>::solve_inner_std` | 0.2 | 0.1 | 0.1 | 0.2 | 0.2 | 0.2 | 0.1 | 0.2 |
| `ticks::total_quiet` | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.1 | 0.2 | 0.2 |
| `Solver::run` | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.1 | 0.1 | 0.2 |
| `mip::cuts::max_frac` | 0.2 | 0.1 | 0.3 | 0.1 | 0.1 | 0.1 | 0.1 | 0.3 |
| `<mip::domain::Domain>::mark_changed` | 0.2 | 0.3 | 0.2 | 0.2 | 0.1 | 0.2 | 0.1 | 0.1 |
| `<simplex::lu::MarkowitzState>::new` | 0.2 | 0.1 | 0.2 | 0.0 | 0.0 | 0.3 | 0.2 | 0.3 |
| `mip::solver::proof_min_activity` | 0.2 | 0.1 | 0.1 | 0.4 | 0.3 | 0.0 | 0.0 | 0.2 |
| `<simplex::lu::MarkowitzState>::find_best_pivot` | 0.2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.3 | 0.1 | 0.8 |
| `simplex::slope_intercept_dual::price_dense_collect` | 0.2 | 0.1 | 0.0 | 0.3 | 0.2 | 0.1 | 0.2 | 0.3 |
| `<std::thread::local::LocalKey<[cell::Cell<u64>; 15]>>::with::<ticks::total_quiet::{closure#1}, f64>` | 0.2 | 0.1 | 0.2 | 0.2 | 0.2 | 0.1 | 0.1 | 0.2 |
| `_mi_malloc_generic` | 0.2 | 0.1 | 0.1 | 0.1 | 0.1 | 0.2 | 0.2 | 0.2 |
| `<mip::domain::Domain>::backtrack_to` | 0.1 | 0.2 | 0.2 | 0.1 | 0.1 | 0.2 | 0.0 | 0.1 |
