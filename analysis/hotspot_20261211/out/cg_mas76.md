命令の総数 14.27 億×10 = 14,270,378,418
| 関数 | 命令 % | D1 ミス/千命令 | LL ミス/千命令 | 条件分岐の予測失敗/千命令 | 条件の失敗率 | 間接の失敗率 |
|---|---|---|---|---|---|---|
| `<_core::mip::cuts::MirEval>::efficacy` | 8.5 | 0.0 | 0.00 | 1.6 | 3.3% | 0% |
| `floor` | 7.3 | 0.0 | 0.00 | 13.1 | 8.6% | 0% |
| `implex::slope_intercept_dual::solve_slope_intercept_dual_impl::<false>` | 5.5 | 16.8 | 0.00 | 7.9 | 4.5% | 41% |
| `<_core::mip::domain::Domain>::propagate_impl` | 3.7 | 1.4 | 0.00 | 1.6 | 0.8% | 0% |
| `<_core::simplex::lu::FtLu>::pair_r_u_permute` | 3.5 | 4.6 | 0.00 | 8.8 | 5.8% | 19% |
| `<_core::mip::fj::Fj>::do_move` | 2.2 | 0.4 | 0.00 | 0.4 | 0.2% | 0% |
| `<_core::mip::domain::Domain>::propose_lower` | 2.1 | 0.1 | 0.00 | 0.7 | 0.5% | 0% |
| `_core::mip::cuts::substitute` | 1.9 | 8.8 | 0.00 | 5.9 | 3.7% | 11% |
| `_core::mip::cmirdelta::lll_multipliers` | 1.9 | 0.3 | 0.00 | 11.1 | 6.4% | 2% |
| `_core::mip::separation::finish_cut_impl` | 1.8 | 7.7 | 0.04 | 5.1 | 3.3% | 2% |
| `<_core::simplex::lu::LuFactors>::l_transpose_gather_cols` | 1.8 | 6.0 | 0.00 | 15.7 | 6.8% | 0% |
| `<_core::mip::solver::Solver>::propagate_cut_pool_incr` | 1.7 | 9.3 | 0.08 | 1.7 | 0.9% | 68% |
| `<_core::mip::solver::Solver>::apply_dual_proofs` | 1.7 | 9.5 | 0.00 | 4.9 | 2.7% | 23% |
| `_core::simplex::slope_intercept_dual::warm_start_basis` | 1.6 | 16.6 | 0.00 | 6.4 | 3.1% | 29% |
| `ash<_core::mip::localmip::St>::{closure#3}::{closure#2}>::{closure#0}>` | 1.6 | 0.4 | 0.00 | 11.2 | 13.7% | 0% |
| `<_core::mip::solver::Solver>::proof_absorb` | 1.6 | 9.0 | 0.00 | 4.0 | 2.0% | 0% |
| `<_core::mip::domain::Domain>::update_activity_mark` | 1.5 | 4.9 | 0.00 | 2.7 | 1.4% | 0% |
| `_core::mip::cuts::cmir_terms` | 1.5 | 3.0 | 0.00 | 10.4 | 6.4% | 6% |
| `_core::mip::cuts::lifted_flow_cover` | 1.2 | 3.8 | 0.00 | 7.7 | 4.2% | 6% |
| `<_core::simplex::lu::FtLu>::solve_transpose_unit_work` | 1.1 | 8.1 | 0.00 | 11.7 | 6.9% | 4% |
| `__memcpy_avx_unaligned_erms` | 1.1 | 87.1 | 0.98 | 19.1 | 5.7% | 0% |
| `ceil` | 1.0 | 0.0 | 0.00 | 0.6 | 0.4% | 0% |
| `64>>>::get_or_init<::row_activities_ref::{closure#0}>::{closure#0}, !>` | 0.9 | 25.9 | 0.00 | 2.5 | 1.2% | 0% |
| `<_core::simplex::lu::LuFactors>::l_active_loop` | 0.9 | 7.7 | 0.00 | 7.5 | 3.6% | 0% |
| `<_core::mip::solver::Solver>::separate` | 0.9 | 7.9 | 0.00 | 3.7 | 2.0% | 13% |
