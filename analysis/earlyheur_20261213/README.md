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

## 5. 木で LP 解からの軽い発見法 (SHIFT_HEURS) を回す比べ (結果は 8 節)

- 作り (コミット 71fb96fbe): `ENOMOTO_MIP_SHIFT_HEURS` に `noinc` を足した。`root` を含まないとき、木では暫定解がない間だけ回す。
  既定は今も `root` (根だけ)。`1` は根と木のすべての節で回す。
- 腕: def (既定)、sh1 (`ENOMOTO_MIP_SHIFT_HEURS=1`)、noinc (`ENOMOTO_MIP_SHIFT_HEURS=noinc`)。EARLYHEUR は付けない。
- 分担表 `shards2.json` (`plan2.py`、build 58255d9d8): 分担 0・1 = P58 1T、2・3 = P58 4T (各 29 問 × 3 腕、60 秒、種 1)、
  4〜13 = lcgproof 19 問 × {1T, 4T} × 3 腕 (300 秒、種 1、1 分担 4 組 = 12 回)。
  回し方: `python analysis/earlyheur_20261213/run.py K analysis/earlyheur_20261213/shards2.json analysis/earlyheur_20261213/res2_sK.jsonl`。
  集計: `summ.py --arms sh1,def res2_s*.jsonl` と `summ.py --arms noinc,def res2_s*.jsonl`。
- EARLYHEUR と LOCKFILL (GtSC) はどちらも暫定解がないときだけ回る。noinc も木で同じ条件を使う。

## 6. 結果: EARLYHEUR (版 ca9f7c79b)

### 6.1 段ごとの数え直し (pre 0〜3、61 問 × {def, eh} × {1T, 4T}、120 秒、GcYE、Xeon 2.30GHz、`pre_summ.py`)

| 段 | def 1T | eh 1T | def 4T | eh 4T |
|---|---|---|---|---|
| A 前処理の終わり | 19 | 21 | 12 | 19 |
| B 根の LP の終わり | 20 (段に来ず 10) | 22 (段に来ず 10) | 18 (段に来ず 5) | 22 (段に来ず 4) |
| C0 根の切除の終わり | 22 (段に来ず 14) | 24 (段に来ず 15) | 31 (段に来ず 9) | 33 (段に来ず 7) |
| C 根の終わり | 32 (段に来ず 14) | 32 (段に来ず 15) | 37 (段に来ず 11) | 36 (段に来ず 10) |

- 段 B で増えた分:
  - 1T: +2 (eh だけ milo-v12-6-r2-40-1・momentum1)。
  - 4T: +4。eh だけは enlight_hard・milo-v12-6-r2-40-1・momentum1・neos-3046615-murg・pk1。
    def だけは neos-3216931-puriri。ただし def 4T は 120 秒のあいだ根の LP の段に来ず、最後に解を持っただけで、4T の揺れと見る。
- 段 C (根の終わり) では差がない。
  - 4T で def だけ解を持ったのが rd-rplusc-21。def は根の LP のあと chain で 12.5 秒に解を出した。eh は根の終わりまで解がなく、19.6 秒に解を出した。
- EARLYHEUR が解を出したのは 14 回で、shift-and-propagate は 0 回、すべて trivial。
  - 1T: milo-v12-6-r2-40-1、momentum1、satellites2-40、satellites2-60-fs。
  - 4T: 上の 4 問のほか、b1c1s1、beasleyC3、enlight_hard、neos-3046615-murg、pk1、s100。
- EARLYHEUR の秒 (回った 101 回):
  - 中央は 0.11 秒、最大は 5.65 秒 (supportcase19 1T)、和は 41.8 秒。
  - 2 秒を超えたのは ns1644855・supportcase19・neos-3402454-bohle の 3 問で、いずれも trivial と shift-and-propagate を両方回して解なし。
  - supportcase19 は手間が同じ 4.4e8 で 1T 5.65 秒・4T 2.42 秒だった。

### 6.2 P58 と lcgproof (`summ.py`、種 1)

| 集合 | 解けた eh / def | 秒の sgm 比 eh/def | 最初の解の sgm 比 | 機械・担当 |
|---|---|---|---|---|
| P58 1T (60 秒) | 42 / 42 | 1.009 | 1.019 | Xeon 2.10GHz、GtTw |
| P58 4T (60 秒) | 48 / 48 | 0.992 | 1.038 | 同上 |
| lcgproof 1T (300 秒) | 14 / 14 | 1.009 | 0.851 | Xeon 2.30GHz、Jwvr |
| lcgproof 4T (300 秒) | 15 / 15 | 0.893 | 0.913 | 同上 |

- crash・killed は 0。
- 1.3 倍を超えて違った組:
  - P58 4T: drayage-25-23、mas76、pk1、roll3000 は eh が速く、mc11、noswot、rout は def が速い。
  - lcgproof 1T: bnatt500 (両方 infeasible) は eh 69.7 秒 / def 34.5 秒。
  - lcgproof 4T: mas76、mik-250-20-75-4、noswot は eh が速い。
  - 最初の解の秒がほぼ同じ組が多く、4T の揺れが大きいと見る。
- P58 で EARLYHEUR が解を出したのは 4T だけで、9 問。shift-and-propagate は neos-911970 の 1 回だけで、ほかは trivial。
  - 1T では mas76・pk1 なども呼び出しの場所で既に暫定解があり、回らない (mas76 1T の最初の解は 0.023 秒)。
- fuzz (`ENOMOTO_MIP_EARLYHEUR=1`、1T・4T、GtTw): 誤答は全種類 0、rc もすべて 0。
  - tiny 0/400、highs 0/300、objint 0/1000、slack 0/1000、domcol 0/2000、eqlit 0/300、fc 0/300、bigbound 0/600、bigm 0/300、sym2 0/300、symrestart 0/200。

### 6.3 読み

- 根の LP の終わり (段 B) に解を持つ問題は 1T で +2、4T で +4 増える。どれも trivial によるもので、秒はほとんど 0.5 秒未満。
- 根の終わり (段 C) と、P58・lcgproof の解く秒には、はっきりした差がない (1T は ±1%)。
  - lcgproof 4T の 0.893 は、mas76・noswot など揺れの大きい問題によるところが大きい。
- shift-and-propagate は、試作の位置ではほぼ解を出さない (P58 4T の neos-911970 の 1 回だけ)。
  - 下調べで解なしのまま 2 秒を超える問題があった。

## 7. 既定化 (2026-12-13、コミット db547a4fc、利用者の決定を HEAD5 経由で)

- `ENOMOTO_MIP_EARLYHEUR` の未設定を `t` (trivial だけ) にした (`env_def!`)。`0`・`off` で前の形 (回さない)、`1` は `ts`
  (計測した形)、`ts` などの文字の指定は今までどおり。
- 根拠は 6 節: 根の LP の終わりに解を持つ問題が 1T 20→22・4T 18→22 (すべて trivial)、P58・lcgproof の秒の sgm 比 0.89〜1.01、
  fuzz 誤答 0。shift-and-propagate は全計測で解を 1 回しか出さず、解なしで 2 秒を超える問題があったので既定に入れない
  (木の SHIFT_HEURS で残すかどうかは 5 節の比べで別に決める)。
- 確かめ: cargo test、check_default は 6 問とも基準と一致 (基準は書き直さない)、fuzz 1T・4T (既定のまま、`fuzz_def.out`) は 11 種類とも誤答 0、rc はすべて 0。

## 8. 結果: SHIFT_HEURS の比べ (版 58255d9d8、EARLYHEUR なし、種 1)

分担 0〜3 は GtTw (Xeon 2.10GHz)、分担 4〜13 は Jwvr (Xeon 2.30GHz) が回した。462 行、crash・killed 0。
集計は `summ.py --arms sh1,def` と `summ.py --arms noinc,def`。

| 集合 | sh1/def 秒の sgm 比 | 解けた sh1 / def | noinc/def 秒の sgm 比 | 解けた noinc / def |
|---|---|---|---|---|
| P58 1T (60 秒) | 1.021 | 41 / 41 | 1.002 | 41 / 41 |
| P58 4T | 1.024 | 48 / 48 | 0.988 | 48 / 48 |
| lcgproof 1T (300 秒) | 0.993 | 13 / 13 | 1.022 | 13 / 13 |
| lcgproof 4T | 1.018 | 15 / 15 | 0.954 | 14 / 15 |

最初の解の秒の比は 0.94〜1.01 で、ほとんど変わらない。多くの問題は、根の段で既に解を持っている。

**sh1 (木のすべての節で回す)**
- 1T でもノード数が既定と違う組が多い (最適まで解けた 52 組中 22 組)。道筋は大きく変わる。
- 遅くなった問題:
  - P58 4T: 10teams 3.1→16.2 秒、30n20b8 17.9→30.0 秒、physiciansched6-2 17.4→32.1 秒、pk1 16.7→24.5 秒
  - mas76 1T: P58 13.8→27.2 秒、lcgproof 11.6→23.0 秒
- 速くなった問題: drayage-25-23 4T 3.3→0.8 秒、swath1 4T 23.7→16.2 秒、neos-2978193-inde 1T 38.0→24.7 秒、wachplan 4T 139.5→106.9 秒。
- 合わせると、中立かやや悪い (+2%)。

**noinc (木では暫定解がない間だけ回す)**
- 1T で最適まで解けた 51 組中 48 組は、ノード数が既定と同じ。
- 違うのは misc07・noswot の 3 組。サブ MIP (自分の暫定解を持たない木) の中で回ったためと見る。
- 4T の差 (lcgproof 0.954、wachplan だけ時間切れ) は、4T の揺れと見る。ただし、P58 1T の misc07 は noinc だと時間切れになり、timtab1 は noinc だと解けた。
- 実質は既定とほぼ同じ形で、得も害も小さい。

**読み**
- どちらの腕も、既定 (`root`) に勝ると言える差はない。
- 既定は今のまま `root` を勧める。
