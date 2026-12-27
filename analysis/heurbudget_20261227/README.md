# 根の解探しの予算越え (2026-12-27)

結論 (種 1 まで): 札 `ENOMOTO_MIP_HEURBUD` の `s` は今の形では既定にできない。RENS の越えた分が trento1 (3 通りとも)・sing326 で最良の解を出していた。種 2・3 (`jobs_s23.json`) は計測中。

## 1. 予算越えの表 (288 問、1T・60 秒・種 1、4 本並列)

`scan.py` (診断 `ENOMOTO_MIP_DEBUG_RHSTAT` の `RHBUD`・`RHSUB` の行) → `res_scan.jsonl`、表は `tab.py`。BOUNDGAP の 65 問・P58・P58 の外の 180 問 (大きい 18 問は除いた)。
予算は `rootcap_left` (`ENOMOTO_MIP_ROOTCAP` の 1 本の上限と全体の残りの小さい方)。1T では手間の秒で数える。
4 本並列なので CPU 秒は直列より長めに出る。予算が 1.5 倍を越え、CPU 0.5 秒を越えたのは解探し 3126 本のうち 44 本 (RENS が 22 本)。

## 2. 越える訳 (コードを読んだものと、表の内訳)

1. **予算を掛けていない**: 期限 (`push_budget`) を掛けるのは Feasibility Pump・ダイビング・局所探索だけ。RENS・RINS・根の被約費用・丸めの類には掛からない。
2. **サブ MIP の上限が置き換わる**: `submip_time_limit` は `rootcap_left` までに縮めるが、1T の既定 (`ENOMOTO_MIP_TICKS` の `u`) は
   手間の期限を別に決め (残りの割合、最大 6 秒。暫定解がなければ最大 20 秒)、時間の上限はその 10 倍の安全網になるので、`rootcap_left` は効かない。
   例: cmflsp50-24-8-8 は予算 2.85 秒に対しサブ MIP の期限 17.6 秒、neos-1354092 は 7.28 秒に対し 17.2 秒。
3. **予算が 0 に近い**: 根の LP の手間の秒が壁時計の 1.6〜2.6 倍に数えられ (sing44: 26 秒の時点で根の LP が 40.85 手間秒)、残りが 0 になる。
   sing44・splice1k1・netdiversion・neos-5049753-cuanza・snp-02-004-104・uccase12・k1mushroom。越えた倍率が数百倍に見えるのはこれで、解探しが長いのではない。
4. **手間に数えない仕事**: interior rounding の内点法は手間の合計に足さない (期限の判定にだけ使う、意図した作り)。academictimetablesmall の RENS は手間 3.46 秒に対し CPU 9.29 秒。

## 3. 直しの試作 `ENOMOTO_MIP_HEURBUD` (既定は切)

`s`: サブ MIP を解くもの、`l`: そのほか、に同じ予算を掛ける。期限は `ticks::over` だけが見る別の期限 (`push_soft`) にしたので、
着かない限り、中のサブ MIP の配分 (`left`・`has_budget`) も道筋も変わらない。予算が 0 に近い問題では既にある下限 `ENOMOTO_T_MIP_ROOTCAP_EACH_MIN` (1 秒) を使う。
計測は、手間が予算を越えた 31 問の ×1・q1・q2 (`jobs_t1.json`、`run_hb.py`、`sum_hb.py`)。

### 結果 (種 1、×1・q1・q2、1T・60 秒、直列、198 本)

(秒+10) の比の幾何平均: `s` 1.001 (87 組)、`l` 0.996 (18 組)。ほとんどが時間切れなので、見るのは解の良し悪し。解なし・悪化も含め、解が違う組はすべて次の表 (`sum_obj.py`)。
差は大きい方の値に対する割合。「止まっていない」組の違いは札の効きではなく、時間切れの際のぶれ。

**hb_l: 組 18、止まった組 12、同じ 15、悪化 1、改善 2**

| | 問題 | 既定の解 | 札の解 | 差 | 予算で止まった解探し |
|---|---|---|---|---|---|
| 悪化 | sing326__q1 s1 | 1.1965e+07 | 1.26762e+07 | +5.6% | randomized rounding |
| 改善 | neos-1367061__q1 s1 | 4.52057e+07 | 3.13205e+07 | -30.7% | int shifting, randomized rounding |
| 改善 | istanbul-no-cutoff__q2 s1 | 260.376 | 247.444 | -5.0% | int shifting |

**hb_s: 組 87、止まった組 71、同じ 68、悪化 8、改善 11**

| | 問題 | 既定の解 | 札の解 | 差 | 予算で止まった解探し |
|---|---|---|---|---|---|
| 悪化 | sing326 s1 | 9.13695e+06 | 4.97273e+08 | +98.2% | RENS |
| 悪化 | trento1__q1 s1 | 7.60171e+07 | 4.26525e+08 | +82.2% | RENS, root reduced cost |
| 悪化 | trento1 s1 | 4.5831e+07 | 1.85811e+08 | +75.3% | RENS, root reduced cost |
| 悪化 | trento1__q2 s1 | 5.63473e+07 | 2.16496e+08 | +74.0% | RENS, root reduced cost |
| 悪化 | neos-5093327-huahum__q2 s1 | 6918 | 8226 | +15.9% | RENS |
| 悪化 | var-smallemery-m6j6__q1 s1 | -130.812 | -121.344 | +7.2% | LP face, RENS, RINS |
| 悪化 | neos-5093327-huahum__q1 s1 | 8022 | 8344 | +3.9% | RENS |
| 悪化 | var-smallemery-m6j6 s1 | -127.281 | -126.969 | +0.2% | LP face, RENS, RINS |
| 改善 | sing326__q2 s1 | None | 1.32767e+07 | 解なしから | (止まっていない) |
| 改善 | sing44__q1 s1 | None | 9.99932e+06 | 解なしから | (止まっていない) |
| 改善 | neos-5093327-huahum s1 | 7760 | 7060 | -9.0% | RENS |
| 改善 | istanbul-no-cutoff__q2 s1 | 260.376 | 247.444 | -5.0% | RENS |
| 改善 | var-smallemery-m6j6__q2 s1 | -136.312 | -143.062 | -4.7% | LP face, RENS, RINS |
| 改善 | neos-5188808-nattai s1 | 0.136254 | 0.130319 | -4.4% | RENS, RINS |
| 改善 | comp21-2idx s1 | 147 | 141 | -4.1% | RENS, root reduced cost |
| 改善 | neos-5188808-nattai__q1 s1 | 0.138472 | 0.134166 | -3.1% | RENS, RENS (LP before cuts) |
| 改善 | fast0507__q2 s1 | 177 | 176 | -0.6% | RENS, root reduced cost |
| 改善 | CMS750_4 s1 | 299 | 298 | -0.3% | RENS, RINS |
| 改善 | germanrr__q1 s1 | 5.24545e+07 | 5.23743e+07 | -0.2% | RENS |

- **越えた分が解を出していた**: trento1 は 3 通りとも、既定では RENS (7.0〜8.2 秒、予算は 2.9 手間秒前後) が 4.65e7〜7.66e7 の解を出すが、札 `s` では 3.6〜3.8 秒で止まり解なし。
  RENS は 1 回目のサブ MIP が期限で終わり、2 回目が解を出す作りで、1 回目だけで予算を使い切る (走査: 1 回目 3.32、2 回目 2.91 手間秒)。sing326 (既定 3.01 秒で発見、札 0.78 秒で止まる)、var-smallemery-m6j6 の q1 (既定 8.53 秒で発見) も同じ。
- neos-5093327-huahum の q1・q2 の悪化は RENS の解ではない (既定の RENS も解なし、15.0 秒)。後の道筋が変わったもの。
- `l` は neos-1367061 で既定 47.2 → 38.8 秒、q1 は時間切れ → 59.1 秒で最適。悪化は sing326 の q1 (+5.6%) の 1 組。

chromaticindex256-8 の q1R・q2R (`res_q1R.jsonl`): `s` で時間切れ → 51.0 秒・49.2 秒で最適。ただし RENS は予算 7.28 手間秒で止まっても CPU 34.1 秒 (既定 41.9 秒、手間は 10.57) で、
手間に数えない仕事が大半 (訳 4)。予算を掛けるだけでは直らない。
