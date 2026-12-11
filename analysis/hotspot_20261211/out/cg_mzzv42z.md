命令の総数 212.82 億×10 = 212,816,085,968
| 関数 | 命令 % | D1 ミス/千命令 | LL ミス/千命令 | 条件分岐の予測失敗/千命令 | 条件の失敗率 | 間接の失敗率 |
|---|---|---|---|---|---|---|
| `<_core::mip::domain::Domain>::update_activity_mark` | 12.1 | 7.3 | 0.00 | 3.5 | 1.7% | 0% |
| `<_core::mip::domain::Domain>::propagate_impl` | 10.5 | 5.4 | 0.00 | 6.5 | 3.4% | 0% |
| `<_core::simplex::lu::FtLu>::pair_r_u_permute_tracked` | 8.0 | 17.4 | 0.00 | 5.3 | 2.5% | 14% |
| `simplex::slope_intercept_dual::solve_slope_intercept_dual_impl::<true>` | 6.6 | 16.1 | 0.00 | 3.6 | 2.3% | 13% |
| `<_core::simplex::lu::FtLu>::permute_out` | 4.9 | 24.8 | 0.00 | 0.0 | 0.0% | 0% |
| `rt::quicksort::<(u32, u32), <(u32, u32) as core::cmp::PartialOrd>::lt>` | 3.1 | 5.1 | 0.03 | 1.3 | 4.0% | 0% |
| `__memset_avx2_unaligned_erms` | 2.6 | 16.0 | 0.02 | 0.2 | 0.0% | 0% |
| `<_core::mip::fj::Fj>::do_move` | 2.2 | 2.6 | 0.00 | 3.9 | 2.1% | 0% |
| `<_core::simplex::lu::FtLu>::u_transpose_sweep_track_live` | 2.2 | 18.4 | 0.00 | 1.3 | 0.7% | 0% |
| `???` | 2.1 | 49.1 | 0.00 | 1.0 | 2.1% | 4% |
| `__memcpy_avx_unaligned_erms` | 2.1 | 37.2 | 0.47 | 1.9 | 0.2% | 0% |
| `<_core::simplex::lu::FtLu>::solve_transpose_unit_work_sparse` | 2.0 | 13.4 | 0.00 | 5.8 | 3.0% | 4% |
| `<_core::mip::solver::Solver>::separate` | 1.7 | 16.0 | 0.00 | 5.1 | 3.1% | 0% |
| `<_core::mip::domain::Domain>::propose_upper` | 1.5 | 1.9 | 0.00 | 1.5 | 1.3% | 0% |
| `_core::simplex::lu::permute_btran_out_capture::<true>` | 1.4 | 28.8 | 0.00 | 0.0 | 0.0% | 47% |
| `_core::mip::cuts::substitute` | 1.4 | 19.0 | 0.00 | 1.9 | 1.1% | 0% |
| `e::quicksort::quicksort::<usize, <usize as core::cmp::PartialOrd>::lt>` | 1.3 | 1.2 | 0.00 | 7.0 | 10.6% | 1% |
| `_core::simplex::slope_intercept_dual::refresh_row` | 1.3 | 17.7 | 0.00 | 3.9 | 2.4% | 0% |
| `table::quicksort::quicksort::<u32, <u32 as core::cmp::PartialOrd>::lt>` | 1.3 | 0.5 | 0.00 | 5.6 | 9.0% | 0% |
| `_core::mip::separation::finish_cut_impl` | 1.2 | 13.8 | 0.00 | 6.5 | 4.0% | 0% |
| `floor` | 1.2 | 0.0 | 0.00 | 10.7 | 5.0% | 0% |
| `ash<_core::mip::localmip::St>::{closure#3}::{closure#2}>::{closure#0}>` | 0.9 | 1.9 | 0.00 | 10.4 | 13.5% | 0% |
| `<_core::simplex::lu::MarkowitzState>::find_best_pivot` | 0.9 | 9.3 | 0.00 | 9.5 | 4.7% | 0% |
| `<_core::mip::domain::Domain>::set_bound` | 0.8 | 7.3 | 0.01 | 0.3 | 0.2% | 0% |
| `<_core::mip::domain::Domain>::propose_lower` | 0.8 | 1.1 | 0.00 | 0.1 | 0.1% | 0% |
