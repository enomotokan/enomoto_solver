# 根で時間を使い切る問題: ROOTCAP の予算、tbfp-network、locks 系の門 (2026-12-25)

**状態: 計測の途中。** src の変更はなし。

## 1. ROOTCAP の予算切れで RINS を飛ばす件: 直しはしない (閉じた、HEAD5 の了承 2026-12-25)

版 f932366cd7、種 1、1 回ずつ、300 秒 (s250r10・irish-electricity は 600 秒)。既定 (def) と `ENOMOTO_MIP_ROOTCAP=0` (off)。
問題: s250r10 (4T だけ)・thor50dday・sorrell3・map10・dano3_5・uccase9・cvs16r128-89・neos-3555904-turama・nursesched-medium-hint03・irish-electricity。

- def が予算切れで RINS を飛ばしたのは 7 回: dano3_5 1T/4T、map10 4T、neos-3555904-turama 1T、thor50dday 1T/4T、uccase9 4T。
- 同じ組の off で RINS が解を出したものは 0 回。4 回は 0.01〜0.17 秒で解なし、3 回 (dano3_5 1T/4T、uccase9 4T) は別の規則 (S3GAP、差が小さい) で飛ばした。
- 最後の解 (def / off): dano3_5 4T 577.36 / 577.02、thor50dday 4T 40627 / 40558、map10 1T −388 / −285、map10 4T −460 / −410、
  nursesched-medium-hint03 4T 1016 / 1036、s250r10 4T −0.12566 / −0.10259、ほかは同じ。RINS による差ではない。
- RINS で大きく良くなったのは、以前の s250r10 1T (−0.0868 → −0.1600) だけ。
- 開け直すなら: 予算切れで飛ばした RINS が、予算なしなら解を出す問題がほかに見つかったとき。

## 2. tbfp-network (版 136cdf55ad、600 秒、種 1)

| | 解 | 下界 | ノード |
|---|---|---|---|
| 1T | 43.96 | 23.663 | 227 |
| 4T | 30.29 | 23.557 | 1374 |

- HiGHS 1.15.1 の 1T の記録 (stuck240_20261207): 根のサブ MIP が 88.8〜275.5 秒の間に 24.163 を出し、整数列の 79.9% が不活性になって再スタート、328 秒で最適。
- 根のサブ MIP の手間の期限 (6 秒) は 1T の原因ではない: `ENOMOTO_MIP_T1ROOTSUB=1 ENOMOTO_MIP_ROOTCAP=0` で、根の被約費用のサブ MIP を 352.5 秒・250 ノード、
  RENS を 117.8 秒・125 ノードまで回しても解なし (解は FJ の 47.25 のまま)。
- 4T は 12-07 の版で根の locks が 30.6 秒に 25.889 を出していた。先端では locks が一度も走らない。`ENOMOTO_MIP_SCIPGATE=os`
  (locks・clique・vbounds を暫定解がないときだけ回す。2026-12-24 に既定) が候補。1T の locks は 12-07 の版でも 9.5 秒で解なし。
- `SCIPGATE=0` との比べは計測中。

## 3. 暫定解があるときの locks 系の成果 (過去のログ)

`lockswin.py` → `lockswin.txt`。`analysis/` のログのうち locks・clique・vbounds が暫定解を出したもの 1298 本 (`locks_hits.txt`。走査は途中で止めたので全部ではない) から、
**根で、先に暫定解があり、それを locks 系が良くした回**だけを拾った。版・設定はまちまちで、最後の解が良くなったかまでは分からない。

- P58 の外の大きい問題に多い。例 (前の解 → locks 系の解): satellites2-60-fs 80 → 18、satellites2-40 80 → 20、map06 −34 → −133、map18 −375 → −550、
  neos-4805882-barwon 55376 → 14171、neos-4260495-otere 22818 → 17831、tbfp-network 74.3 → 25.9、momentum1 527463 → 211815、sing326 4.65e8 → 2.21e7、
  neos-3216931-puriri 160820 → 81380、neos-662469 1126250 → 695722、s250r10 4T −0.1122 → −0.1577。

## 4. SCIPGATE を既定にしたときの計測で解が悪くなった問題 (P58)

束 (`FIXPOINT_RELTOL`・`TREERR`・`SCIPGATE`、S1・S4 は `SHIFTPROP_BACKTRACKS` も) と前の既定の比べ。どちらかが時間切れの組の最良の解、束の側:

| 記録 | 良い | 悪い | 同じ |
|---|---|---|---|
| 1T 種 3・4 (300 秒) | 6 | 4 | 10 |
| 4T 種 3・4 (300 秒) | 4 | 5 | 7 |
| 4T 種 1〜5 (`res_pre2E4T`) | 14 | 22 | 14 |
| 1T 種 1〜5 (`res_pre2F`) | 14 | 14 | 28 (ほかに片方が解なし 1) |

- 0.1% を超えて悪くなったのは blp-ar98・bppc4-08・cvs16r128-89・gen-ip002・gen-ip054・mas74・neos-1456979・ran14x18-disj-8・supportcase26・timtab1 で、
  mas74 と timtab1 以外は、別の種か別の記録で良い側にも出ている。束なので SCIPGATE だけの影響は分けられない。
- P58 の時間切れの問題には、tbfp のように「早く出る悪い解を locks が大きく良くする」型が見当たらない。P58 の計測では、この型の損は見えない。
