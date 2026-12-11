命令の総数 21.55 億×10 = 21,553,831,085
| 関数 | 命令 % | D1 ミス/千命令 | LL ミス/千命令 | 条件分岐の予測失敗/千命令 | 条件の失敗率 | 間接の失敗率 |
|---|---|---|---|---|---|---|
| `<_core::mip::cuts::MirEval>::efficacy` | 11.3 | 0.0 | 0.00 | 1.9 | 3.8% | 0% |
| `floor` | 10.0 | 0.0 | 0.00 | 15.2 | 10.1% | 0% |
| `<_core::mip::domain::Domain>::propagate_impl` | 8.3 | 1.1 | 0.00 | 2.0 | 0.9% | 0% |
| `_core::mip::cuts::substitute` | 4.9 | 3.9 | 0.00 | 7.0 | 4.1% | 1% |
| `<_core::simplex::lu::FtLu>::pair_r_u_permute` | 4.9 | 4.2 | 0.00 | 8.7 | 4.8% | 12% |
| `implex::slope_intercept_dual::solve_slope_intercept_dual_impl::<false>` | 4.6 | 15.2 | 0.00 | 9.8 | 5.8% | 40% |
| `<_core::mip::domain::Domain>::propose_lower` | 2.5 | 0.0 | 0.00 | 16.7 | 13.3% | 0% |
| `<_core::mip::domain::Domain>::propose_upper` | 2.3 | 0.1 | 0.00 | 1.8 | 1.4% | 0% |
| `_core::mip::cuts::lifted_flow_cover` | 1.9 | 1.4 | 0.00 | 6.8 | 3.7% | 4% |
| `<_core::mip::conflict_pool::LitConflictPool>::propagate_inner` | 1.8 | 9.9 | 0.00 | 7.2 | 3.1% | 16% |
| `regation_highs::<<_core::mip::solver::Solver>::separate::{closure#27}>` | 1.7 | 7.6 | 0.00 | 12.4 | 6.7% | 2% |
| `_core::mip::cuts::cmir_terms` | 1.7 | 2.9 | 0.00 | 11.1 | 5.8% | 2% |
| `<_core::mip::solver::Solver>::apply_dual_proofs` | 1.2 | 12.0 | 0.00 | 5.3 | 2.9% | 29% |
| `<_core::simplex::lu::FtLu>::permute_out` | 1.1 | 8.0 | 0.00 | 1.6 | 1.8% | 0% |
| `<_core::simplex::lu::FtLu>::solve_transpose_unit_work` | 1.1 | 7.9 | 0.00 | 11.0 | 6.0% | 18% |
| `__memcpy_avx_unaligned_erms` | 1.1 | 77.9 | 0.49 | 22.5 | 7.6% | 0% |
| `<_core::mip::domain::Domain>::update_activity_mark` | 1.0 | 4.6 | 0.00 | 4.6 | 2.3% | 0% |
| `ceil` | 1.0 | 0.0 | 0.00 | 4.1 | 3.0% | 0% |
| `th_aggregation::<<_core::mip::solver::Solver>::separate::{closure#27}>` | 0.9 | 6.0 | 0.00 | 8.5 | 5.0% | 20% |
| `<_core::simplex::lu::FtLu>::u_transpose_sweep_track` | 0.9 | 7.1 | 0.00 | 9.8 | 5.1% | 0% |
| `_mi_theap_realloc_zero` | 0.9 | 2.3 | 0.00 | 0.9 | 0.7% | 0% |
| `<_core::mip::solver::Solver>::proof_absorb` | 0.8 | 10.3 | 0.00 | 4.5 | 2.2% | 0% |
| `_core::simplex::slope_intercept_dual::refresh_row` | 0.8 | 8.4 | 0.00 | 7.2 | 4.3% | 0% |
| `<_core::simplex::lu::LuFactors>::l_transpose_gather_cols` | 0.8 | 6.7 | 0.00 | 10.5 | 4.3% | 0% |
| `mi_free` | 0.7 | 12.8 | 0.00 | 1.7 | 1.2% | 0% |
