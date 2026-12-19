命令の総数 49.86 億×10 = 49,861,409,631
| 関数 | 命令 % | D1 ミス/千命令 | LL ミス/千命令 | 条件分岐の予測失敗/千命令 | 条件の失敗率 | 間接の失敗率 |
|---|---|---|---|---|---|---|
| `<_core::mip::domain::Domain>::propagate_impl` | 25.4 | 2.6 | 0.00 | 5.4 | 2.5% | 0% |
| `<_core::mip::domain::Domain>::propose_lower` | 8.9 | 0.0 | 0.00 | 0.9 | 0.6% | 0% |
| `<_core::mip::domain::Domain>::update_activity_mark` | 7.6 | 2.4 | 0.00 | 3.0 | 1.5% | 0% |
| `_core::mip::cuts::substitute` | 5.0 | 5.3 | 0.00 | 14.0 | 8.5% | 1% |
| `<_core::mip::cuts::MirEval>::efficacy` | 4.2 | 0.0 | 0.00 | 4.2 | 6.3% | 0% |
| `__memset_avx2_unaligned_erms` | 2.6 | 14.0 | 0.15 | 1.5 | 0.2% | 0% |
| `floor` | 2.6 | 0.0 | 0.00 | 21.8 | 12.7% | 0% |
| `_core::mip::cuts::lifted_flow_cover` | 2.5 | 1.4 | 0.00 | 15.2 | 9.2% | 19% |
| `_core::mip::cuts::cmir_terms` | 2.3 | 1.0 | 0.00 | 14.6 | 8.4% | 3% |
| `<_core::simplex::lu::FtLu>::pair_r_u_permute_tracked` | 2.2 | 9.5 | 0.00 | 6.1 | 2.9% | 0% |
| `regation_highs::<<_core::mip::solver::Solver>::separate::{closure#27}>` | 1.8 | 5.4 | 0.00 | 22.6 | 12.9% | 8% |
| `simplex::slope_intercept_dual::solve_slope_intercept_dual_impl::<true>` | 1.7 | 18.9 | 0.00 | 5.8 | 3.5% | 51% |
| `th_aggregation::<<_core::mip::solver::Solver>::separate::{closure#27}>` | 1.7 | 5.2 | 0.00 | 10.9 | 7.5% | 17% |
| `<_core::simplex::lu::FtLu>::permute_out` | 1.5 | 12.9 | 0.00 | 0.2 | 0.2% | 0% |
| `_core::mip::cuts::generate_cuts_impl` | 1.2 | 0.2 | 0.00 | 9.6 | 5.0% | 0% |
| `mi_free` | 1.1 | 3.1 | 0.00 | 0.6 | 0.4% | 0% |
| `<_core::simplex::lu::FtLu>::solve_transpose_unit_work_sparse` | 1.0 | 7.5 | 0.00 | 9.3 | 4.8% | 14% |
| `__tls_get_addr` | 0.9 | 0.9 | 0.00 | 2.5 | 1.5% | 0% |
| `mi_theap_malloc_aligned` | 0.9 | 1.9 | 0.00 | 5.9 | 3.2% | 0% |
| `<_core::mip::solver::Solver>::cutpool_prop_cut` | 0.9 | 7.6 | 0.00 | 6.7 | 3.9% | 0% |
| `__memcpy_avx_unaligned_erms` | 0.7 | 55.7 | 0.45 | 10.1 | 1.6% | 0% |
| `<_core::mip::solver::Solver>::propagate_cut_pool_incr` | 0.7 | 18.2 | 0.00 | 4.0 | 2.1% | 16% |
| `<alloc::raw_vec::RawVecInner>::finish_grow` | 0.7 | 0.2 | 0.00 | 17.3 | 17.1% | 0% |
| `mi_malloc_aligned` | 0.6 | 0.2 | 0.00 | 0.0 | 0.0% | 0% |
| `_core::mip::cuts::cmirdelta_extend` | 0.6 | 3.9 | 0.00 | 14.6 | 9.8% | 1% |
