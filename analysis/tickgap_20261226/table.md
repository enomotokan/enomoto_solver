合計: 22 問、CPU 3318 秒、手間 2041 秒、数えの道具 49 秒、手間を足す関数の外 380 秒

| まとまり | CPU 秒 | 手間の秒 | 比 | 不足の大きい問題 (CPU/手間) | 数え過ぎの大きい問題 |
|---|---|---|---|---|---|
| 単体法の本体 (LU の外) | 815 | 316 | 2.58 | s100 107/12, supportcase12 92/14, proteindesign122trx11p8 56/11 | square47 44/54 |
| 前処理・木の世話・その他 | 585 | 274 | 2.14 | square47 83/19, proteindesign122trx11p8 92/34, thor50dday 44/0 | cost266-UUE 16/32, savsched1 26/35 |
| 伝播・LCG | 598 | 349 | 1.71 | ns1760995 125/43, neos-3555904-turama 79/28, cost266-UUE 50/13 | neos-3046615-murg 21/38, neos-4532248-waihi 64/75 |
| LU の分解 | 215 | 100 | 2.15 | thor50dday 65/1, neos-873061 20/3, lotsize 42/29 | neos-860300 3/4 |
| 分離・カット | 201 | 117 | 1.71 | neos-873061 27/8, thor50dday 19/4, savsched1 14/0 | cost266-UUE 14/20, neos-860300 5/6 |
| LU の求解 (FTRAN・BTRAN) | 729 | 721 | 1.01 | lotsize 82/32, thor50dday 38/5, cost266-UUE 53/32 | savsched1 61/126, neos-5188808-nattai 68/94 |
| FJ・Local-MIP | 93 | 164 | 0.56 | s100 16/14, neos-5188808-nattai 7/6 | square47 9/25, netdiversion 3/14 |

| 順 | 場所 | まとまり | CPU 秒 | 不足の秒 (見積もり) | 多い問題 (不足の秒) |
|---|---|---|---|---|---|
| 1 | `src/simplex/slope_intercept_dual.rs:5271 solve_slope_intercept_dual_impl` | 単体法の本体 (LU の外) | 187 | 118 | s100 26, supportcase12 14, proteindesign122trx11p8 10 |
| 2 | `src/simplex/lu.rs:1435 eliminate` | LU の分解 | 75 | 66 | thor50dday 52, neos-873061 11, lotsize 1 |
| 3 | `src/simplex/slope_intercept_dual.rs:10849 price_row_prefetch` | 単体法の本体 (LU の外) | 92 | 57 | neos-873061 12, s100 11, neos-4532248-waihi 7 |
| 4 | `src/mip/domain.rs:1643 propagate_row` | 伝播・LCG | 118 | 40 | ns1760995 20, neos-3555904-turama 5, ex9 5 |
| 5 | `src/mip/domain.rs:1930 tighten_le_row` | 伝播・LCG | 70 | 39 | cost266-UUE 16, savsched1 13, s100 6 |
| 6 | `src/mip/domain.rs:882 update_activity_mark` | 伝播・LCG | 67 | 37 | neos-3555904-turama 12, ns1760995 10, ex9 4 |
| 7 | `src/simplex/slope_intercept_dual.rs:10755 chuzc1_filter` | 単体法の本体 (LU の外) | 50 | 36 | s100 17, neos-873061 4, neos-4532248-waihi 4 |
| 8 | `src/mip/domain.rs:1629 row_sides` | 伝播・LCG | 50 | 31 | ns1760995 22, neos-3555904-turama 6, ex9 2 |
| 9 | `src/simplex/slope_intercept_dual.rs:10710 prefetch_read` | 単体法の本体 (LU の外) | 43 | 31 | s100 15, neos-873061 5, neos-4532248-waihi 4 |
| 10 | `src/mip/domain.rs:2190 analyze_multi_bumps` | 伝播・LCG | 56 | 27 | bab6 15, neos-3555904-turama 4, square47 3 |
| 11 | `src/simplex/slope_intercept_dual.rs:10798 dual_update_prefetch` | 単体法の本体 (LU の外) | 38 | 25 | s100 10, neos-873061 4, neos-4532248-waihi 3 |
| 12 | `src/mip/domain.rs:3714 comp_add` | 伝播・LCG | 42 | 24 | ns1760995 21, cost266-UUE 2, bab6 1 |
| 13 | `src/simplex/slope_intercept_dual.rs ?` | 単体法の本体 (LU の外) | 34 | 23 | s100 5, supportcase12 3, neos-873061 2 |
| 14 | `src/simplex/slope_intercept_dual.rs:4122 refresh_row` | 単体法の本体 (LU の外) | 41 | 23 | bab6 4, neos-5188808-nattai 3, ns1760995 3 |
| 15 | `src/mip/mod.rs:15017 dominated_binary_fixings_b` | 前処理・木の世話・その他 | 35 | 22 | proteindesign122trx11p8 19, neos-4532248-waihi 2, neos-873061 1 |
| 16 | `src/simplex/slope_intercept_dual.rs:9510 polish_with_true_bounds` | 単体法の本体 (LU の外) | 24 | 17 | supportcase12 9, proteindesign122trx11p8 3, neos-5188808-nattai 2 |
| 17 | `src/simplex/slope_intercept_dual.rs:4740 get` | 単体法の本体 (LU の外) | 22 | 16 | supportcase12 7, proteindesign122trx11p8 4, neos-5188808-nattai 1 |
| 18 | `src/simplex/lu.rs:8060 l_transpose_hyper_out` | LU の求解 (FTRAN・BTRAN) | 53 | 16 | lotsize 12, thor50dday 2, neos-4532248-waihi 2 |
| 19 | `src/mip/domain.rs ?` | 伝播・LCG | 26 | 14 | neos-3555904-turama 8, ns1760995 2, ex9 1 |
| 20 | `src/simplex/lu.rs:3957 axpy` | LU の求解 (FTRAN・BTRAN) | 103 | 13 | thor50dday 3, cost266-UUE 3, lotsize 2 |

## 手間の方が多い関数の上位

| 手間を足す関数 | CPU 秒 | 手間の秒 |
|---|---|---|
| `src/mip/fj.rs:864 fj2_search_shared` | 15 | 152 |
| `src/simplex/lu.rs:5218 new` | 16 | 100 |
| `src/simplex/lu.rs:7952 u_transpose_sweep_heap` | 22 | 94 |
| `src/mip/lcg.rs:2952 run_under_inner` | 28 | 77 |
| `src/simplex/lu.rs:7182 pair_r_u_permute_tracked` | 245 | 288 |
| `src/mip/lcg.rs:2921 run_under` | 13 | 56 |
| `src/simplex/lu.rs:7482 add_zero_rhs_solve_ticks` | 0 | 30 |
| `src/mip/cuts.rs:1827 cmir_terms` | 1 | 23 |
| `src/mip/cuts.rs:1782 cmir_terms_hnfcut` | 3 | 22 |
| `src/mip/domain.rs:1930 tighten_le_row` | 81 | 100 |
