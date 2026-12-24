# FACEEFF2=ab・SEPCLK=pct の既定化の確かめ (JJTM、2026-12-24、利用者の承認・HEAD5 の依頼)

版: 前の先端 = JCST の RR2FIX=WShb の既定化 `1915ecbd83`、新 = それを取り込んで FACEEFF2・SEPCLK を既定にした `eb82972dd7`。

- check_default (基準は JCST が書き直した ref_default.json、mik-250-20-75-4 が 5483): 新の既定・新で `ENOMOTO_MIP_FACEEFF2=0 ENOMOTO_MIP_SEPCLK=0` とも 6 問一致。
- 1T の P58 の 48 問 (analysis/removeA_20261224/cmp.py、種 1、tick の行 1004):
  - 前の先端 / 新で `=0`: 違う 0 (切れば前の形と同じ)。
  - 新 / 新 (2 回目): 違う 0 (1T の決定性)。
  - 前の先端 / 新: 違う 1。eil33-2 の round 11 の FACEEFF (面 4 本 3.789e7 ticks、他 3 本 3.758e7 ticks) が keep → off (`a` の狙いどおり)。
    ノード数 7986・目的値は同じ。ほかの 47 問は tick の行まで一致。
  - `=0` を渡すため、cmp.py の写しに環境変数を足して使った (写しは残していない)。
- fuzz 一式 (analysis/cleanup_20261223/fuzz_def.sh、新の既定): 1T・4T とも 15 本、rc 0、bad 0 (symrestart は種 200 で bad 0)。
  REFBAD 134 は前からある HiGHS 側の 1 件。
- 前の先端 c47d1fe7a に ab+pct を当てた形 (abpct_default.patch) でも、check_default 6 問一致・fuzz bad 0・48 問は eil33-2 の同じ 1 行だけが違った。
- cargo test は push_checked で通す。
