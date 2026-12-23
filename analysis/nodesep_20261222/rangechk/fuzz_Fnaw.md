# ENOMOTO_T_DUAL_RANGE_CHECK=2 の fuzz (Fnaw、highspy 1.16.1、2026-12-23、FMjE の依頼)

版は先端 9a327c847 (`/home/user/es_fz`、`cargo build --release`)。a2_fuzz.out と同じ 12 本を、1T・4T (ENOMOTO_MIP_THREADS) × 既定 (=1)・=2 で回した。
出力: fuzz_<1T|4T>_<def|r2>_Fnaw.out。

| | smallcoef の BAD | 種 128・193・1404 | smallcoef 以外 |
|---|---|---|---|
| 1T 既定 | 124 / 2000 (refbad 42) | どれも BAD でない | bad 0 (slack は mismatches 0) |
| 1T =2 | 124 / 2000 (refbad 42) | どれも BAD でない | bad 0 (slack は mismatches 0) |
| 4T 既定 | 126 / 2000 (refbad 42) | 193 だけ BAD (下) | bad 0 (slack は mismatches 0) |
| 4T =2 | 126 / 2000 (refbad 42) | 193 だけ BAD (下) | bad 0 (slack は mismatches 0) |

- BAD の種の集まりは、1T・4T とも既定と =2 で全く同じ (片方だけの種は 0)。
- 4T の種 193 は「Optimal −118.00049018739104 (HiGHS) / not_solved −118.00009784890337 (当方)」で、当方が終わらずに (状態 not_solved) 返した型。
  値の誤答の型 A (最適と返して値が違う) ではなく、既定と =2 で同じ。1T では種 193 は BAD でない。
- 前の記録 (a2_fuzz.out) の smallcoef の BAD は 1T 130 だった。今回は 124 (版が進んだ分)。
