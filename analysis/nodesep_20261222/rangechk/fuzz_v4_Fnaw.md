# ENOMOTO_T_DUAL_RANGE_CHECK=4 の fuzz (Fnaw、highspy 1.16.1、2026-12-23、FMjE の依頼)

版は先端 f1e287c73 (06047d1b7 を含む、`/home/user/es_fz`)。前回 (fuzz_Fnaw.md) と同じ 12 本を、1T・4T × 既定・=4 で回した。出力: fuzz_<1T|4T>_<def|r4>_v4_Fnaw.out。

| | smallcoef の BAD | 種 128・193・1404 | smallcoef 以外 |
|---|---|---|---|
| 1T 既定 | 124 / 2000 (refbad 42) | どれも BAD でない | bad 0 (slack は mismatches 0) |
| 1T =4 | 124 / 2000 | どれも BAD でない | bad 0 |
| 4T 既定 | 126 / 2000 | 193 だけ (not_solved、前回と同じ) | bad 0 |
| 4T =4 | 128 / 2000 | 193 だけ (同じ) | bad 0 |

- 1T は BAD の種の集まりが既定と =4 で全く同じ。
- 4T の =4 だけに出た種は 589 と 1621 の 2 つ。どちらも「HiGHS は Optimal、当方は not_solved (終わらずに返した)」の型で、値の誤答ではない
  (589: not_solved 27.501 / HiGHS 27.501、1621: not_solved −44.0 / HiGHS −42.122)。
- 1 問ずつ 3 回ずつ回し直すと (4T、REL_GAP=1e-9): 589 は既定の 3 回目で BAD (not_solved) になり、=4 では 3 回とも BAD でない。1621 は既定・=4 とも 3 回とも BAD でない。
  1T の =4 では 2 問とも BAD でない。→ 4T の非決定な not_solved で、=4 のせいではないと見る (種 193 と同じ型)。
- 追記 (HEAD5 の依頼): 種 1621 だけを 4T で 5 回ずつ (f1e287c73): 既定は 2 / 5 回で BAD (not_solved −44.0)、=4 は 0 / 5 回。
  既定でも not_solved が出るので、589 と同じ 4T の非決定の型。=4 の 4T 固有の問題ではない。
