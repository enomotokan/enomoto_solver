# PRGROW と 4T の並列の試作 (PRBPAR・PARHOLD・PARLCG) を組んだ比べ (2026-12-13、親 HEAD5 の依頼)

PRGROW (`ENOMOTO_MIP_PRGROW=1`、analysis/lockfill_20261213 の 6 節) を、HJZ2 の並列の試作 (analysis/parlcg_20261213) と組んで 4T で測り直した。

- 版: d79369e18 (src)。HJZ2 の PARLCG の直し 7cca74c644 を含む。ORBEDGE の既定化 (abf437d78) は含まない。
- 腕 (どれも 4T):
  - def: 今の既定
  - hold: `PRBPAR=1 PARHOLD=pr`
  - holdpg: hold + `PRGROW=1`
  - par: hold + `PARLCG=p`
  - parpg: par + `PRGROW=1`
- 集合: P58 (60 秒) と lcgproof 19 問 (300 秒)、種 1。
- 台本: plan.py、run.py、summ.py。集計の全文は summ.out。

## 結果 (秒の sgm 比、ずらし 1 秒。解けた数と crash・killed も示す)

| 比べ | P58 4T | lcgproof 4T |
|---|---|---|
| holdpg / hold (PRGROW の効き) | 0.985 (48 / 48) | 0.977 (15 / 15) |
| parpg / par (PRGROW の効き) | 0.973 (48 / 48) | 0.894 (15 / 14) |
| par / hold (PARLCG の効き) | 0.991 (48 / 48) | 1.083 (14 / 15) |
| hold / def | 1.021 (48 / 48) | 0.983 (15 / 14) |
| holdpg / def | 1.005 (48 / 48) | 0.960 (15 / 14) |
| parpg / def | 0.985 (48 / 48) | 0.952 (15 / 14) |

crash・killed はどの腕も 0。

- PRGROW は、hold と par のどちらに足しても両方の集合で速くなる。
  単独の計測 (lockfill_20261213 の 6 節、既定に足した形) では lcgproof 4T が 1.125 だったが、並列の試作と組むと遅くならない。
  単独の計測で遅くなった noswot・mas76 は、今回は 5 腕とも 14〜19 秒で差がない (noswot 既定 16.0、holdpg 18.2、parpg 14.0)。
  mas74 は 既定 93.9、hold 137.0、holdpg 167.0、par 110.4、parpg 142.6 秒で、PRGROW を足すと 1.2〜1.3 倍遅い。
- chromaticindex1024-7 は PRGROW で 19.4 → 10.9 秒 (holdpg / hold)。
- par / hold は lcgproof で 1.083。PARLCG=p で wachplan が時間切れになり、neos859080 も 6.1 → 16.6 秒と遅くなる。
  plan2 で HJZ2 が見た「PARLCG=p は何も閉じない」と合う。
- parpg / par の 0.894 は、主に par 側の wachplan 時間切れ・neos859080 の遅れを PRGROW が戻した分による。
- lcgproof の mas74 は hold 系の 3 腕すべてで既定より遅い (93.9 → 137〜167 秒)。PRBPAR・PARHOLD の側の性質。
