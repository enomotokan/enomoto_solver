# EARLYHEUR: LP 解を使わない軽い発見法を根の LP の前に回す (2026-12-13、GcYE)

親 HEAD5 の依頼 (利用者の指示)。「軽くてほぼ自明なヒューリスティクスを、すべて最初に回す形にする」。印は `ENOMOTO_MIP_EARLYHEUR` (既定は切)。

## 1. 今の作りの読み

- trivial (`heuristics.rs` の `trivial`: 全部 0・全部下限・全部上限・ロックの少ない側の 4 種を目標にして固定・伝播し、連続部分は LP で解く) は、
  根の LP の後の根のヒューリスティクスの中 (solver.rs の simple rounding・ZI round・rounding・shifting の後) で、暫定解がないときに回る。
- shift-and-propagate (`shift_and_propagate`) は、根のヒューリスティクスの後ろの方 (ダイビングの後) で、暫定解がない間 (`noinc_like`) だけ回る。
  コメントに「LP を使わない最後の手段 (先に使うと質の悪い解で他の暫定解探しを止めてしまう)」とある。
- HiGHS は trivial を根の LP の前に回す (HighsMipSolver.cpp 204〜260)。
- どちらも LP 解は使わない。中の手間の上限は、伝播が非零数の 20 倍 (+10^6)、連続部分の LP が反復 max(2 × ノードの平均反復, 1000)。
  連続部分の LP は `save_state`・`restore_state` で挟むので、LP の状態は戻る。
- 依頼の 2 の前提について: `ENOMOTO_MIP_SHIFT_HEURS` の既定は `root` (solver.rs の `shift_heurs_mode`) で、根では simple rounding・ZI round・
  rounding (lock rounding)・shifting・int shifting とも既定で回っている。切なのは木の中だけ。HEAD5 に確かめ中 (2026-12-13)。

## 2. 作り (コミット 53426f0cb)

- 置き場所: solver.rs の根の LP の直前、VB01 (`ENOMOTO_MIP_VB01` の `b`) の前。PRELCG・ROOTLCG・`presolve_end` の印より前。
- 条件: 外側の求解 (`!params.submip`、従の写しでない `snap.is_none()`)、暫定解がない、定義域が矛盾していない、時間が残っている。
  再スタートの後の根でも、暫定解がなければ回る。
- 文字: `t` = trivial (4 種)、`s` = shift-and-propagate (`t` の後、まだ暫定解がなければ)、`1` = `ts`。
  `ENOMOTO_MIP_NO_TRIVIAL`・`ENOMOTO_MIP_NO_SHIFTPROP` が立っていればその分は回さない。
- 手間の枠: 各関数の中の上限 (上の 1 節) に加え、`s` は `t` が使った手間 (`crate::ticks::total` の差) が、この求解のここまでの手間を超えたら回さない。
  決め打ちの秒は使わない。
- 根の LP の後の元の位置の呼び出しは変えない (暫定解がまだなければそのまま回る)。
- 数え: 標準エラーに `EARLYHEUR: ran [...] found <出どころ> objective <値> ticks <手間> (solve so far <手間>) secs <秒> at <求解の秒>` を 1 行出す。

## 3. 下調べ (1T、5 秒、`ENOMOTO_MIP_EARLYHEUR=1`、版 53426f0cb)

PRESOLINC 2 回目 (analysis/presolinc_20261212) で ours 1T が根の LP の終わり (段 B) に解を持たなかった 47 問と、HiGHS が自明な点 (z・u) で解を得た
supportcase10・sorrell3。5 秒の中で EARLYHEUR の行が出たのは 33 問 (残りは前処理が長いか、前処理の発見法で解がある)。

- 解を出した: milo-v12-6-r2-40-1 (trivial、0.12 秒)、momentum1 (trivial、0.53 秒)、n5-3 (trivial、0.01 秒)。
  milo-v12-6-r2-40-1・momentum1 は PRESOLINC 1 回目で「HiGHS だけが根の終わりに解を持つ」組にあった。
- 出さなかった 30 問の秒: ほとんど 0.1 秒未満。重いのは dano3_3・dano3_5 (trivial 1.1 秒、手間が求解のそれまでを超えたので `s` は回さず)、
  istanbul-no-cutoff (trivial 0.16 秒、同じく `s` なし)、ns1952667 (0.37 秒)。

## 4. 計測 (予定)

- 版: (push 後の先端)。台本:
  - `pre.py K` (K = 0〜3): PRESOLINC の段ごとの解の有無を {def, eh} × {1T, 4T} で数え直す。問題は `pre_problems.json`
    (PRESOLINC 2 回目で ours の 1T か 4T が前処理の終わりに解を持たなかった 61 問。ほかは暫定解があって EARLYHEUR が回らない)。集計は `pre_summ.py`。
  - `run.py K` (分担表 `shards.json`、`plan.py` が作る): 分担 0 = P58 1T、1 = P58 4T (60 秒、種 1)、2〜8 = lcgproof 19 問 × {1T, 4T} (300 秒、種 1)。集計は `summ.py`。
  - `fuzz.sh`: `T="1 4" EXTRA="ENOMOTO_MIP_EARLYHEUR=1" L=analysis/earlyheur_20261213/fuzz_logs bash analysis/earlyheur_20261213/fuzz.sh`。

## 5. 木で LP 解からの軽い発見法 (SHIFT_HEURS) を回す比べ (予定)

- 作り (コミット 71fb96fbe): `ENOMOTO_MIP_SHIFT_HEURS` に `noinc` を足した。`root` を含まないとき、木では暫定解がない間だけ回す。
  既定は今も `root` (根だけ)。`1` は根と木のすべての節で回す。
- 腕: def (既定)、sh1 (`ENOMOTO_MIP_SHIFT_HEURS=1`)、noinc (`ENOMOTO_MIP_SHIFT_HEURS=noinc`)。EARLYHEUR は付けない。
- 分担表 `shards2.json` (`plan2.py`、build 58255d9d8): 分担 0・1 = P58 1T、2・3 = P58 4T (各 29 問 × 3 腕、60 秒、種 1)、
  4〜13 = lcgproof 19 問 × {1T, 4T} × 3 腕 (300 秒、種 1、1 分担 4 組 = 12 回)。
  回し方: `python analysis/earlyheur_20261213/run.py K analysis/earlyheur_20261213/shards2.json analysis/earlyheur_20261213/res2_sK.jsonl`。
  集計: `summ.py --arms sh1,def res2_s*.jsonl` と `summ.py --arms noinc,def res2_s*.jsonl`。
- EARLYHEUR と LOCKFILL (GtSC) はどちらも暫定解がないときだけ回る。noinc も木で同じ条件を使う。
