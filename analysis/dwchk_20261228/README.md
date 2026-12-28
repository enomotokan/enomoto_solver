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

## 3. 照合の側の欠陥: 書き出しの番号の重なり (12-28 22 時台 UTC、手順 2 の途中)

- 手順 2 の q1r0_1T の binkar10_1 で「誤り」が 23 個出た。最終の答えは 6742.200024 の optimal で正しい。
- 原因は解き手の答えではなく照合の側にあった。
  - 木の再始動 (TREE restart) の後に DWBOUND が作り直されると、書き出しの番号 (`self.stats[0]`) が 0 から振り直される。
  - そのため 2 回目の p<i>.mps が 1 回目のファイルを上書きし、照合は 1 回目の DWPRICE 行を 2 回目の小問題と比べていた。
  - 写しが残った 20 個はすべて、同じ番号の最後の行は HiGHS 以下 (正しい)。誤りと出たのは 1 回目の行で、1 回目の答えが 2 回目の小問題の最適値より上という形 (例 p1: 1 回目 −20.2、2 回目の小問題の最適 −151.3)。
- 全ログで番号が重なったのは 2 走だけ: この走 (522 行中、番号は 316 種) と、洗い出しの dws008-01 (×1・1T、421 行中 247 種、誤り 0 と出ていた)。この 2 走では 1 回目の価格付けを照合できていない。
- 直し:
  - src (dwbound.rs): 書き出しの番号をプロセスで 1 つの数え (AtomicUsize) にした。診断の環境変数のときだけ動き、解き方は変わらない。
  - run.py: 番号が重なったら最後の行だけを照合し、前の行は unk に数える (古い版の守り)。
- 2 走の古い行は `res_overwritten.jsonl`、ログは `logs/overwritten/`、写しは `bad/overwritten/` に移した。
  直した build (39d7d1643c にこの診断の直しだけを当てたもの) で 2 走と手順 2 の残りを流し直す。
