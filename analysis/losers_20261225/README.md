# losers: sidebyside で HiGHS に負けた 28 問の測り直し (HEAD5 12-25 14:56)

- 対象: sidebyside_20261224 (当方 a705edf3b9 と HiGHS 1.16.1、600 秒、種 1) で、(秒+10) の比が 2 以上の負け、または HiGHS だけが解けた 28 問。
- 当方だけを、今日の既定化・直しが入った先端 57caf001f1 と旧版 a705edf3b9 で回した (600 秒、種 1、直列)。HiGHS の秒は sidebyside の値をそのまま使う。
- 負けていた側 (問題, スレッド数) の 38 組は、旧版と先端を同じ台で続けて回した (段 A)。負けていなかった側の 18 組は先端だけ (段 B)。
- 台: JOBS 0〜17 と 37〜45 は FVQq (res.jsonl、Xeon 2.30GHz)、JOBS 18〜36 は Gkoa (res_Gkoa.jsonl、Xeon 2.80GHz、boot 22ac2a8a)。
  sidebyside の HiGHS は別の台なので、先端/HiGHS の比には台の差が混ざる。先端/旧版の比は同じ台の 2 版の比。
- 旧版の秒は、横並びの元の記録ではなく、今回同じ台で測り直した値。元の記録を使うと、負けた問題を選んだぶん旧版が悪く出る。
- 表は `python3 summ.py` (下はその出力)。

## 結果の要点

- 負けが消えた 9 組 (38 組中): neos-933966 1T、neos-1171448 1T、fiball 1T、ex9 1T、qap10 1T、dano3_3 1T、dano3_5 1T・4T、swath3 4T。
  ただし (秒+10) で 2 倍未満になっただけの組が多く、秒そのもので HiGHS より速いのは neos-933966 1T・neos-1171448 1T・fiball 1T の 3 組だけ。
- 先端/旧版の (秒+10) 相乗平均は 0.760 (38 組)。両版とも時間切れの 18 組 (比 1) を除くと 0.593 (20 組)。
- 旧版より遅く出たのは unitcal_7 1T 1.21、qap10 1T 1.29、swath3 1T 1.55。unitcal_7 は Eug が種 1〜4 で、qap10・swath3 は FVQq が
  種 1〜4 で確かめる (drive_seeds.py、res_seeds.jsonl)。
- 段 B で新しく負けに入った unitcal_7 4T (sidebyside 158 秒 → 236 秒) と ex10 1T (50 → 55 秒) は、台が違い、旧版を並べていないので、版の差かどうかは分からない。
- 残る負けの多くは、両版とも 600 秒の時間切れ (csched008・csched007・nexp・satellites2-60-fs・fast0507・traininstance6・sct2・net12・k1mushroom・
  neos-2075418-temuka・neos-3216931-puriri・neos-873061・brazil3・tr12-30)。

## 表

| 問題 | スレッド | 負けの側 | HiGHS | 旧版 a705edf3b9 | 先端 57caf001f1 | 先端/HiGHS | 先端/旧版 | 台 | 判定 |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| neos-933966 | t1 | 負け | 29 | 時間切れ | 10 | 0.50 | 0.03 | FVQq | 負けが消えた |
| neos-933966 | t4 | 負け | 25 | 473 | 83 | 2.65 | 0.19 | FVQq | 負けが残る |
| neos-4413714-turia | t1 | 負け | 36 | 337 | 280 | 6.32 | 0.83 | FVQq | 負けが残る |
| neos-4413714-turia | t4 | 負け | 33 | 時間切れ | 304 | 7.24 | 0.51 | FVQq | 負けが残る |
| neos-1171448 | t1 | 負け | 29 | 134 | 18 | 0.71 | 0.20 | FVQq | 負けが消えた |
| neos-1171448 | t4 |  | 32 |  | 68 | 1.85 |  | Gkoa |  |
| csched008 | t1 | 負け | 164 | 時間切れ | 時間切れ | 3.51 | 1.00 | FVQq | 負けが残る |
| csched008 | t4 |  | 時間切れ |  | 時間切れ | 1.00 |  | Gkoa |  |
| csched007 | t1 |  | 時間切れ |  | 時間切れ | 1.00 |  | Gkoa |  |
| csched007 | t4 | 負け | 584 | 時間切れ | 時間切れ | 1.03 | 1.00 | FVQq | 負けが残る |
| neos-911970 | t1 | 負け | 8 | 44 | 29 | 2.16 | 0.73 | FVQq | 負けが残る |
| neos-911970 | t4 | 負け | 6 | 22 | 22 | 2.04 | 1.00 | FVQq | 負けが残る |
| unitcal_7 | t1 | 負け | 91 | 398 | 481 | 4.85 | 1.21 | FVQq | 負けが残る |
| unitcal_7 | t4 |  | 83 |  | 236 | 2.63 |  | Gkoa | 新しく負け |
| nexp-150-20-8-5 | t1 | 負け | 179 | 時間切れ | 時間切れ | 3.23 | 1.00 | FVQq | 負けが残る |
| nexp-150-20-8-5 | t4 | 負け | 163 | 時間切れ | 時間切れ | 3.52 | 1.00 | FVQq | 負けが残る |
| fiball | t1 | 負け | 128 | 355 | 45 | 0.40 | 0.15 | FVQq | 負けが消えた |
| fiball | t4 |  | 86 |  | 44 | 0.56 |  | Gkoa |  |
| ex9 | t1 | 負け | 6 | 23 | 20 | 1.88 | 0.93 | FVQq | 負けが消えた |
| ex9 | t4 | 負け | 7 | 28 | 25 | 2.05 | 0.91 | FVQq | 負けが残る |
| ex10 | t1 |  | 21 |  | 55 | 2.13 |  | Gkoa | 新しく負け |
| ex10 | t4 | 負け | 20 | 67 | 61 | 2.38 | 0.93 | FVQq | 負けが残る |
| qap10 | t1 | 負け | 66 | 86 | 113 | 1.63 | 1.29 | FVQq | 負けが消えた |
| qap10 | t4 |  | 70 |  | 58 | 0.85 |  | Gkoa |  |
| tr12-30 | t1 | 負け | 228 | 時間切れ | 時間切れ | 2.56 | 1.00 | FVQq | 負けが残る |
| tr12-30 | t4 |  | 250 |  | 379 | 1.50 |  | Gkoa |  |
| supportcase33 | t1 | 負け | 260 | 時間切れ | 567 | 2.14 | 0.95 | FVQq | 負けが残る |
| supportcase33 | t4 |  | 328 |  | 111 | 0.36 |  | Gkoa |  |
| supportcase7 | t1 |  | 80 |  | 128 | 1.54 |  | FVQq |  |
| supportcase7 | t4 | 負け | 83 | 287 | 263 | 2.94 | 0.92 | FVQq | 負けが残る |
| satellites2-60-fs | t1 | 負け | 260 | 時間切れ | 時間切れ | 2.26 | 1.00 | FVQq | 負けが残る |
| satellites2-60-fs | t4 | 負け | 228 | 時間切れ | 時間切れ | 2.56 | 1.00 | FVQq | 負けが残る |
| dano3_3 | t1 | 負け | 87 | 145 | 141 | 1.56 | 0.97 | FVQq | 負けが消えた |
| dano3_3 | t4 |  | 83 |  | 107 | 1.26 |  | FVQq |  |
| dano3_5 | t1 | 負け | 439 | 時間切れ | 583 | 1.32 | 0.97 | FVQq | 負けが消えた |
| dano3_5 | t4 | 負け | 354 | 時間切れ | 417 | 1.17 | 0.70 | FVQq | 負けが消えた |
| swath3 | t1 | 負け | 107 | 383 | 時間切れ | 5.20 | 1.55 | Gkoa | 負けが残る |
| swath3 | t4 | 負け | 57 | 235 | 107 | 1.76 | 0.48 | Gkoa | 負けが消えた |
| fast0507 | t1 | 負け | 282 | 時間切れ | 時間切れ | 2.09 | 1.00 | Gkoa | 負けが残る |
| fast0507 | t4 |  | 138 |  | 128 | 0.94 |  | FVQq |  |
| traininstance6 | t1 | 負け | 590 | 時間切れ | 時間切れ | 1.02 | 1.00 | Gkoa | 負けが残る |
| traininstance6 | t4 |  | 569 |  | 264 | 0.47 |  | FVQq |  |
| sct2 | t1 | 負け | 357 | 時間切れ | 時間切れ | 1.66 | 1.00 | Gkoa | 負けが残る |
| sct2 | t4 |  | 時間切れ |  | 532 | 0.89 |  | FVQq |  |
| net12 | t1 | 負け | 428 | 時間切れ | 時間切れ | 1.39 | 1.00 | Gkoa | 負けが残る |
| net12 | t4 |  | 459 |  | 4 | 0.03 |  | FVQq |  |
| k1mushroom | t1 | 負け | 411 | 時間切れ | 時間切れ | 1.45 | 1.00 | Gkoa | 負けが残る |
| k1mushroom | t4 | 負け | 392 | 時間切れ | 時間切れ | 1.52 | 1.00 | Gkoa | 負けが残る |
| neos-2075418-temuka | t1 | 負け | 480 | 時間切れ | 時間切れ | 1.24 | 1.00 | Gkoa | 負けが残る |
| neos-2075418-temuka | t4 | 負け | 460 | 時間切れ | 時間切れ | 1.30 | 1.00 | Gkoa | 負けが残る |
| neos-3216931-puriri | t1 |  | 時間切れ |  | 時間切れ | 1.00 |  | FVQq |  |
| neos-3216931-puriri | t4 | 負け | 547 | 時間切れ | 時間切れ | 1.10 | 1.00 | Gkoa | 負けが残る |
| neos-873061 | t1 |  | 時間切れ |  | 時間切れ | 1.00 |  | FVQq |  |
| neos-873061 | t4 | 負け | 406 | 時間切れ | 時間切れ | 1.47 | 1.00 | Gkoa | 負けが残る |
| brazil3 | t1 |  | 時間切れ |  | 時間切れ | 1.00 |  | FVQq |  |
| brazil3 | t4 | 負け | 529 | 時間切れ | 時間切れ | 1.13 | 1.00 | Gkoa | 負けが残る |

先端/旧版 の (秒+10) 相乗平均 (旧版はこの台で測り直した値): 0.760 (38 組)
  うち、どちらかの版が解けた組だけ: 0.593 (20 組。両版とも時間切れの組は比 1 として上に入っている)
負け = (先端の秒+10)/(HiGHS の秒+10) が 2 以上、または HiGHS だけが解けた。負けが消えた = 負けの側でこれに当たらなくなった
負けが消えた 9: neos-933966 t1, neos-1171448 t1, fiball t1, ex9 t1, qap10 t1, dano3_3 t1, dano3_5 t1, dano3_5 t4, swath3 t4
残る負け 31: neos-933966 t4, neos-4413714-turia t1, neos-4413714-turia t4, csched008 t1, csched007 t4, neos-911970 t1, neos-911970 t4, unitcal_7 t1, unitcal_7 t4 (新), nexp-150-20-8-5 t1, nexp-150-20-8-5 t4, ex9 t4, ex10 t1 (新), ex10 t4, tr12-30 t1, supportcase33 t1, supportcase7 t4, satellites2-60-fs t1, satellites2-60-fs t4, swath3 t1, fast0507 t1, traininstance6 t1, sct2 t1, net12 t1, k1mushroom t1, k1mushroom t4, neos-2075418-temuka t1, neos-2075418-temuka t4, neos-3216931-puriri t4, neos-873061 t4, brazil3 t4
負けの側で、秒そのものでまだ HiGHS より遅い 35: neos-933966 t4, neos-4413714-turia t1, neos-4413714-turia t4, csched008 t1, csched007 t4, neos-911970 t1, neos-911970 t4, unitcal_7 t1, nexp-150-20-8-5 t1, nexp-150-20-8-5 t4, ex9 t1, ex9 t4, ex10 t4, qap10 t1, tr12-30 t1, supportcase33 t1, supportcase7 t4, satellites2-60-fs t1, satellites2-60-fs t4, dano3_3 t1, dano3_5 t1, dano3_5 t4, swath3 t1, swath3 t4, fast0507 t1, traininstance6 t1, sct2 t1, net12 t1, k1mushroom t1, k1mushroom t4, neos-2075418-temuka t1, neos-2075418-temuka t4, neos-3216931-puriri t4, neos-873061 t4, brazil3 t4
