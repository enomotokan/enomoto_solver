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
