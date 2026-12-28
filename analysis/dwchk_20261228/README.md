# dwchk: 列生成 (DWBOUND) の価格付けの答えの総当たりの照合 (2026-12-28、HEAD5 の依頼、Gkoa)

- 発端: PRB_LAST の控えが行・目的の違う価格付けの小問題に漏れ、DW の答えを誤らせた (analysis/dwleak_20261228)。
  直し (PrbLastScope) の入った先端で、DWBOUND が働く問題の価格付けの答えをすべて HiGHS (ギャップ 0) と突き合わせる。
- 版: 39d7d1643c (worktree es_cr。PrbLastScope は 1f6d22d233 で入っている)。boot_id 5b3f76a8-0e8d-4781-af2c-eeaf2e36f4c6。
  - 1f6d22d233 で 2 問 (10teams・30n20b8、どちらも価格付け 0 回) を流したところで止めていた。版を揃えるため捨てて流し直す。
- 照合: `ENOMOTO_MIP_DWBOUND_DUMP` で書き出した小問題 p<i>.mps を highspy (ギャップ 0、60 秒、1 スレッド) で解き、
  DWPRICE 行から ../dwleak_20261228/chk.py と同じ決まりで作った下界 lb が HiGHS の最適値を 1e-6·max(1,|v|) より上回れば誤り。
  HiGHS が 60 秒で最適を出さないものは unk。誤りの小問題は bad/ に写し、他は消す。結果は各行の "dw" {n, bad, unk, bad_ids}。
- 手順:
  1. 洗い出し `jobs_scan.json` (P58 ∪ rel240g の all、256 問、×1、1T、60 秒) → `res_scan.jsonl`。dw.n>0 の問題を拾う。
  2. 拾った問題で、×1・q1・q2 (q は REORDER 既定と ENOMOTO_MIP_REORDER=0 の両方)、1T・4T。
- 誤りが 1 つでも出たら、その時点で HEAD5 に知らせる。

## 1. 洗い出しの結果 (256 問、×1・1T・60 秒)

- optimal 87、time_limit 166、infeasible 3。固まり・落ちなし。
- 価格付けが働いたのは 16 問、小問題は合わせて 11459 個。**誤り 0**。
  - HiGHS が 60 秒で最適を出さず照合できなかった (unk) もの 15 個 (graphdraw-domain 14、neos-1456979 1)。
- 働いた 16 問 (`dwprobs.txt`) と小問題の数: nexp-150-20-8-5 6135、graphdraw-domain 1040、peg-solitaire-a3 990、milo-v12-6-r2-40-1 540、
  brazil3 431、dws008-01 421、neos-911970 392、tr12-30 360、binkar10_1 316、mcsched 260、h80x6320d 237、rout 180、
  cvs16r128-89 67、neos-3627168-kasai 44、neos-1456979 26、noswot 20。

## 2. 並びとスレッド数を変えた照合 (測る前に書いた)

- `mkjobs2.py` → `jobs2.json` (144 走): 16 問 × {4T の ×1} + {4T・1T} × {q1・q2} × {REORDER 既定・ENOMOTO_MIP_REORDER=0}。60 秒、種 1。
  - 4T の ×1 を先に流す (HEAD5 の指定)。1T の ×1 は洗い出しで済んでいる。
  - q は `../frac_20261226/permute_mps.py 元 先 1|2` で作り、作業用の置き場に置く。
- 結果は `res2.jsonl`。決まりは 1 節と同じ。
