# 根の解探しの予算越え (2026-12-27)

途中の記録。札 `ENOMOTO_MIP_HEURBUD` の計測はこれから。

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
