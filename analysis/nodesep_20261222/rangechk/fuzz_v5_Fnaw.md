# ENOMOTO_T_DUAL_RANGE_CHECK=5 の fuzz (Fnaw、highspy 1.16.1、2026-12-23、FMjE の依頼)

版は先端 469c6aa00 (d21e26d4a を含む、`/home/user/es_fz`)。前回と同じ 12 本を 1T・4T で =5 だけ回した (fuzz_<1T|4T>_r5_v5_Fnaw.out)。
既定の比べ先は前回の v4 の既定 (f1e287c73、fuzz_<1T|4T>_def_v4_Fnaw.out)。

| | smallcoef の BAD (=5 / v4 の既定) | 種 128・193・1404 | smallcoef 以外 |
|---|---|---|---|
| 1T | 124 / 124、種の集まりは同じ | どれも BAD でない | bad 0 (slack は mismatches 0) |
| 4T | 126 / 126 | どれも BAD でない (v4 の既定は 193 が not_solved) | bad 0 (slack は mismatches 0) |

- 4T の差は 2 種だけ: =5 で 589 が BAD (not_solved 27.501、値は HiGHS と同じ)、193 が BAD でない。どちらも 4T の非決定な not_solved の型
  (fuzz_v4_Fnaw.md: 589 は既定でも 3 回に 1 回、193 は既定・=2・=4 で not_solved)。値の誤答は出ていない。
