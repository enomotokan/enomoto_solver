# PRESOLINC: 前処理の終わり・根の LP の前後・根の終わりに暫定解があるか (enomoto と HiGHS 1.16.1、2026-12-12)

HEAD5 の依頼 (利用者の承認あり)。木に入る前のどの段で暫定解を持っているかを、240 問 × 2 ソルバー × 1T・4T で数える。

> **2026-12-12 追記: 正しい結果は 8 節 (2 回目、版 81b2efbd5)。** 1〜5 節は 1 回目 (08ccc381d) の記録で、ours の段の印に 2 つの欠陥があった (7 節)。
> 1. ours の `root_end` は根の切除のループの終わりで、根の発見法 (丸め・RENS・被約費用のサブ MIP など) の前だった。1 回目の C は ours に不利。
> 2. 段の印を最初の 1 回だけ記録したので、成分分解 (COMPSPLIT) の小さな求解の時刻が `presolve_end`・`root_lp` に入った行があった。
> 2 回目は `root_heur_end` (根の発見法の後、木に入る直前) の印を足してそこで打ち切り、成分分解した ours の組は表から除いた。

## 1. 測り方

- 版: enomoto は 08ccc381d (src に手の変更なし)。HiGHS は highspy 1.16.1。
- 問題: `analysis/rel240d_20261209/problems.json` の all (240 問)。種 1、時間の上限 120 秒。1 台で 1 つずつ解く。
- 計算機: Intel Xeon @ 2.10GHz / 16 GB (全行で同じ)。
- 台本: `run.py` (計測)、`summ.py` (集計)、`subdiag.py` (5 節の追加の調べ)。結果: `res.jsonl` (960 行 = 240 問 × 4 腕)、`subdiag.jsonl`。
- ours: 診断 `ENOMOTO_MIP_PHASE_INC` (このために足した、記録だけで解く道筋は変えない) で段の時刻を出す。
  - `presolve_end` (根の LP を解き始める直前)、`root_lp` (根の LP を解き終えた直後)、`root_end` (根の切除・発見法が終わって木に入る直前)。
  - `chain_first` (PRECHAIN の FJ・Local-MIP が最初に解を見つけた時刻)、`prelcg_sol` (前処理の LCG が最初に解を見つけた時刻)。
  - `ENOMOTO_MIP_TRACE_INC` の `MIP-INC` 行 (主の暫定解の更新)。時刻はすべて外側の時計 (求解の始めから)。
  - `root_end` が出た 0.2 秒後に打ち切る (木は測らない)。
- HiGHS: `mip_max_nodes = 1` で根の直後に止める。ログの解の行の先頭の文字 (出どころ)、Expl. (0 なら根の中)、時刻を拾う。
  - 出どころの文字 (HighsMipSolverData の kSolutionSource): J = Feasibility Jump、L = Sub-MIP (根では被約費用のサブ MIP・RENS など)、
    R = 乱択の丸め、C = 中心の丸め、S = LP の解、T = ノードの評価、H = 発見法、z・u・l・p = 自明な点 (0・上限・下限・…)、P = 空の MIP、X = 利用者の解。
  - 根の LP より前に走る出どころは J・l・p・u・z・P・X。

## 2. 段の定め方 (summ.py)

- A 前処理の終わり: ours は `presolve_end` の時点で、主の暫定解・`chain_first`・`prelcg_sol` のどれかがある。HiGHS は前処理だけで解けたときだけ (HiGHS の
  ログには前処理の終わりの時点の解の行がない。J は前処理の後・根の LP の前に走るので B に入る)。
- B 根の LP の終わり: ours は `root_lp` の時点で同じ。HiGHS は根の LP の前の出どころ (J・l・p・u・z・P・X) で Expl. = 0 の解がある。
- C 根の終わり (木の入口): ours は `root_end` の時点で同じ。HiGHS は Expl. = 0 の解の行がある。
- 段に来る前に解き終わったときは、終わりの結果で数える。120 秒で段に来なかったときは、それまでに見つけた解で数え、「段に来ず」として別に数える。

## 3. 1 回目の結果 (欠陥あり、参考): 段ごとに解がある問題の数 (240 問)

| 段 | ours 1T | HiGHS 1T | ours 4T | HiGHS 4T |
|---|---|---|---|---|
| A 前処理の終わり | 183 (段に来ず 1) | 2 | 188 (段に来ず 2) | 2 |
| B 根の LP の終わり | 185 (段に来ず 23) | 123 | 193 (段に来ず 16) | 122 |
| C 根の終わり (木の入口) | 193 (段に来ず 33) | 187 (段に来ず 67) | 210 (段に来ず 25) | 186 (段に来ず 66) |

- HiGHS の A の 2 は前処理だけで解き終わった問題。HiGHS は根の LP の前に J (Feasibility Jump) などで 122〜123 問に解を持つ。
- ours は前処理の中 (1T は主の求解の前の発見法と前処理の LCG、4T はそれに PRECHAIN) で 183〜188 問に解を持つ。
- HiGHS の「段に来ず」66〜67 は、根の途中で 120 秒に達した問題 (根の切除の回しが長い)。ours の「段に来ず」は 25〜33。
- ours の最初の解の出どころ: 1T は主 135・前処理の LCG 59・なし 46。4T は PRECHAIN 122・前処理の LCG 72・主 16・なし 30。
- HiGHS の根 (Expl. = 0) の解の出どころ (1T、問題の数): 出た L 140・J 118・R 53・C 33・S 12・z 12・u 6・H 3・T 2。最初の解は J 103・L 26・R 26・z 12・S 6・C 6・u 6。4T もほぼ同じ。

## 4. 1 回目 (欠陥あり、参考): 根の終わりに片方だけが解を持つ問題

括弧は HiGHS の根の解の出どころの文字 (全部) と、最初の解の時刻。

### 1T (40 問: HiGHS だけ 17、ours だけ 23)

- HiGHS だけ: academictimetablesmall (J, 2.1 s)、highschool1-aigio (J, 10.5 s)、neos-4532248-waihi (J, 50.9 s)、physiciansched6-2 (J・L, 1.7 s)、
  cmflsp50-24-8-8 (L, 15.0 s)、germanrr (L, 78.4 s)、icir97_tension (L, 4.7 s)、milo-v12-6-r2-40-1 (L, 4.8 s)、momentum1 (L, 38.4 s)、
  neos-4387871-tavua (L, 21.2 s)、neos-5093327-huahum (L, 21.4 s)、sp150x300d (L・S, 0.0 s)、lotsize (L・R, 4.5 s)、swath1 (L・R, 1.1 s)、
  unitcal_7 (C・L, 9.4 s)、dano3_5 (C・L・R, 22.1 s)、istanbul-no-cutoff (C・L・R, 2.5 s)
- ours だけ: buildingenergy、enlight_hard、fhnw-binpack4-48、gfd-schedulen180f7d50m30k18、ic97_potential、k1mushroom、lectsched-5-obj、
  neos-1456979、neos-2657525-crna、neos-3004026-krka、neos-3024952-loue、neos-3656078-kumeu、ns1208400、ns1760995、nursesched-medium-hint03、
  radiationm40-10-02、rail01、rail02、rocI-4-11、rocII-5-11、s100、square41、square47

### 4T (30 問: HiGHS だけ 3、ours だけ 27)

- HiGHS だけ: cmflsp50-24-8-8 (L, 14.1 s)、momentum1 (L, 38.8 s)、ex10 (前処理で解き終わり、解の行なし)
- ours だけ: buildingenergy、co-100、enlight_hard、fhnw-binpack4-48、gfd-schedulen180f7d50m30k18、ic97_potential、irish-electricity、k1mushroom、
  lectsched-5-obj、neos-1456979、neos-2657525-crna、neos-2746589-doon、neos-3004026-krka、neos-3024952-loue、neos-3656078-kumeu、ns1116954、
  ns1208400、ns1760995、nursesched-medium-hint03、radiationm40-10-02、rail01、rocI-4-11、rocII-5-11、s100、satellites2-60-fs、square41、square47

- 1T の HiGHS だけ 17 問のうち 15 問は 4T では ours も解を持つ (4T では PRECHAIN の FJ・Local-MIP が加わる)。4T にも残るのは cmflsp50-24-8-8・momentum1 (どちらも L)。ex10 は HiGHS が 16 秒で最適まで解き終わる (表の前、根の解の行なし) のに、ours は前処理に 50〜66 秒かかって根の LP が 120 秒で終わらない (1T は 119.96 秒にやっと解が 1 つ出て「両方あり」に数わる)。
- 「ours だけ」は、HiGHS が根の途中で 120 秒に達して解なしのもの (rail01・rail02・square41・square47 など大きな問題) を含む。

## 5. 1 回目の subdiag (取りやめ)

1 回目では取りやめ (8.4 節で 2 回目に実施)。`subdiag.py` も `root_end` で打ち切るので、1 の欠陥のため根の発見法の行が取れない (academictimetablesmall 1T で確かめた:
ログは `root_end` の後に「ROOTCAP h: root heuristics budget …」「root heuristic simple rounding: none」… と続いたところで切れている)。
印を直した版で回し直す。

## 7. 欠陥と直し方 (2 回目で実施)

- 根の発見法の後、木に入る直前 (solver.rs の「after the root heuristics」の root_lcg_tick の後) に `root_heur_end` の印を足し、打ち切りをそこにする。
- 段の印を主の求解 (成分に分けた小さな求解・前処理の中の求解でないもの) に限る。
- 案では ours の 2 腕だけ回し直すつもりだったが、台をまたぐ時刻の揺れを避けるため、2 回目は 4 腕すべてを 4 台で回し直した (1 問の 4 腕は同じ台)。

## 6. 注意

- HiGHS の A は、ログに前処理の終わりの時点の解の行がないので、前処理だけで解けたときしか数えられない (J は B に入る)。A で HiGHS を ours と比べるのは公平でない。
- ours は `root_end` で打ち切り、HiGHS は `mip_max_nodes = 1` で止めたので、C は「木の 1 ノード目に入る前」の比べ。
- 種は 1 つだけ。4T は時刻で揺れるので、境目の問題 (根の終わりの直前に見つかるもの) は種で入れ替わりうる。

## 8. 2 回目の結果 (版 81b2efbd5、これが正しい結果)

### 8.1 測り方 (1 回目との違い)

- 版 81b2efbd5 (9d3bb705e の直し入り、src に手の変更なし、cargo test 通過)。highspy 1.16.1、種 1、120 秒は 1 回目と同じ。
- 直し: 根の発見法の後、`SMT tree` (木に入る直前) に `root_heur_end` の印を足した (主の求解だけ: `!params.submip && snap.is_none()`)。
  成分分解 (COMPSPLIT) の中の求解では段の印を `compsplit` に置き換え、最初の解の時刻にも数えない (mod.rs の phase_inc)。
- ours は `root_heur_end` が出た 0.2 秒後に打ち切る。C は `root_heur_end`、参考に C0 (`root_end` = 根の切除の終わり、発見法の前) も出す。
- 4 台 (FVbj・Gsd6・GtSC・Jwvr) で 60 問ずつ (`shards.json`、1 回目の時間の和で LPT)。1 問の 4 腕は同じ台。計算機はどれも Intel Xeon @ 2.10GHz / 16 GB。
- 結果: `res2_s0〜3.jsonl` (各 240 行、計 960 行、crash なし)。`subdiag2_s0〜3.jsonl` (計 6 行)。集計は `python summ.py res2_s*.jsonl`。
- HiGHS が 120 秒で止まらず 240 秒で外から止めた行 (returncode "timeout"、結果なし、解の行は拾えている): neos-5049753-cuanza 1T、neos-3402454-bohle 1T・4T、
  neos-4532248-waihi 1T・4T、s100 1T。
- 成分分解した ours の組 (17 問、1T・4T とも同じ問題) は段がないので表から除いた (8.3)。表は残りの 223 問。
- 注 (2026-12-12、GtSC の指摘): この版では、前処理の中で PRECHAIN・前処理の LCG が出した解が record_incumbent を通らず、`MIP-INC` の行と
  first_solution_time は前処理の終わりまで遅れて記録される (chromaticindex1024-7 で 2.0 秒の解が 10.7 秒)。summ.py の解の時刻は `MIP-INC` だけでなく、
  見つけたその場で出す `chain_first` (prechain.rs) と `prelcg_sol` (prelcg.rs の on_solution) の印との最小をとるので、段ごとの有無の数え
  (A〜C) と「最初の解の出どころ」はこの遅れの影響を受けない。ただし `incs` (MIP-INC) の最初の時刻だけを見て前処理の中の解の時刻を比べると遅れて見える。

### 8.2 段ごとに解がある問題の数 (223 問)

| 段 | ours 1T | HiGHS 1T | ours 4T | HiGHS 4T |
|---|---|---|---|---|
| A 前処理の終わり | 178 | 2 | 170 (段に来ず 1) | 2 |
| B 根の LP の終わり | 179 (段に来ず 18) | 114 | 177 (段に来ず 11) | 114 |
| C0 根の切除の終わり (発見法の前、参考) | 182 (段に来ず 26) | 173 (段に来ず 61) | 196 (段に来ず 17) | 173 (段に来ず 60) |
| C 根の終わり (木の入口) | 191 (段に来ず 31) | 173 (段に来ず 61) | 199 (段に来ず 21) | 173 (段に来ず 60) |

- ours の根の発見法 (C0 → C) で解を持つ問題は 1T で 9、4T で 3 増える。
- ours の最初の解の出どころ (223 問): 1T は主 134・前処理の LCG 57・なし 32。4T は PRECHAIN 112・前処理の LCG 70・主 18・なし 23。
- HiGHS の根 (Expl. = 0) の最初の解 (1T): J 96・L 25・R 24・z 11・C 6・u 5・S 4・なし 52。出た出どころ (問題の数): L 131・J 109・R 51・C 31・z 11・S 10・u 5・H 3・T 2。4T もほぼ同じ。
  L は Sub-MIP (kSolutionSourceSubMip。根では被約費用のサブ MIP・RENS など) で、局所探索ではない。

### 8.3 根の終わりに片方だけが解を持つ問題

括弧は HiGHS の根の解の出どころと最初の解の時刻。

- 1T (28 問: HiGHS だけ 5、ours だけ 23)
  - HiGHS だけ: cmflsp50-24-8-8 (L, 14.1 s)、germanrr (L, 67.2 s)、neos-3216931-puriri (L, 85.3 s)、neos-4532248-waihi (J, 49.1 s)、satellites2-40 (J, 7.8 s)
  - ours だけ: buildingenergy、enlight_hard、fhnw-binpack4-48、gfd-schedulen180f7d50m30k18、ic97_potential、k1mushroom、neos-1456979、neos-2657525-crna、
    neos-3004026-krka、neos-3024952-loue、neos-3656078-kumeu、ns1208400、ns1760995、nursesched-medium-hint03、radiationm40-10-02、rail01、rail02、
    rocI-4-11、s100、satellites2-60-fs、square41、square47、wachplan
- 4T (28 問: HiGHS だけ 1、ours だけ 27)
  - HiGHS だけ: cmflsp50-24-8-8 (L, 13.0 s)
  - ours だけ: buildingenergy、csched008、enlight_hard、fhnw-binpack4-48、gfd-schedulen180f7d50m30k18、ic97_potential、irish-electricity、k1mushroom、
    neos-1456979、neos-2657525-crna、neos-2746589-doon、neos-3004026-krka、neos-3024952-loue、neos-3656078-kumeu、ns1116954、ns1208400、ns1760995、
    nursesched-medium-hint03、radiationm40-10-02、rail01、rd-rplusc-21、rocI-4-11、s100、satellites2-60-fs、square41、square47、wachplan
- 1 回目の「HiGHS だけ」(1T 17・4T 3) からの変わり方:
  - academictimetablesmall・physiciansched6-2・icir97_tension・sp150x300d は成分分解の組で、表の外に出た (1 回目は欠陥 2 で段の時刻が誤っていた)。
  - milo-v12-6-r2-40-1・momentum1・neos-4387871-tavua・neos-5093327-huahum・lotsize・swath1・unitcal_7・dano3_5・istanbul-no-cutoff は、
    ours も根の発見法 (C0 → C の間) で解を持つようになった (欠陥 1)。highschool1-aigio は 2 回目では前処理の LCG の解が根の LP の前にあった。
  - ex10 は 2 回目では表の外 (ours が根の LP を終えず、最後に解を 1 つ持つので「両方あり」)。HiGHS は 16 秒で解き終わり、ours は前処理に 37〜56 秒かかるのは 1 回目と同じ。
- 1T でだけ HiGHS が勝つ 4 問のうち、neos-4532248-waihi・satellites2-40・germanrr は 4T では ours も PRECHAIN で解を持ち (2.5・1.5・9.1 s)、neos-3216931-puriri は 4T では主の求解が 29 s に解を持つ (この行は `root_end` の印が出ずに `root_heur_end` だけ出ている)。

成分分解した ours の組 (17 問、表の外): academictimetablesmall、comp21-2idx、icir97_tension、lectsched-5-obj、mzzv42z、n5-3、neos-5052403-cygnet、ns1830653、
physiciansched3-3、physiciansched6-2、rocII-5-11、seymour、seymour1、sp150x300d、supportcase33、uccase12、uccase9。
このうち 120 秒の時点で ours に解がないのは 1T の icir97_tension・physiciansched3-3 だけ (HiGHS は icir97_tension に根で解あり、physiciansched3-3 は HiGHS も根で解なし)。

### 8.4 HiGHS だけの組で、ours の根でサブ MIP・RENS が回ったか (subdiag.py)

`subdiag.py K` で ours を詳しいログ (`ENOMOTO_MIP_LOG`・`ENOMOTO_MIP_SUBMIP_VERBOSE`) で回し直し、`root_heur_end` で打ち切った。
ノード数は `SMT end` 行の nodes (根の直下の depth 1 のサブ MIP。RENS の中の入れ子 depth 2 は除く)。ログの全文 (logs_subdiag2/) はコミットしていない。

| 問題 | T | ours の段の時刻 (秒) | 根の発見法の予算 | 被約費用のサブ MIP | RENS (根) |
|---|---|---|---|---|---|
| cmflsp50-24-8-8 | 1 | 根 LP 3.7、切除の終わり 97.2、発見法の終わり 112.9 | 20.9 s (1 手 8.8 s) | 回らず (0.00 s) | 回った: 上限 0.50 s で 0 ノード (時間切れ)、LP before cuts も 0 ノード |
| cmflsp50-24-8-8 | 4 | 根 LP 2.2、切除の終わり 93.1、発見法の終わり 112.2 | 25.2 s (1 手 10.1 s) | 回らず (0.00 s) | 並列で回った: 10.1 s で 4 ノード (時間切れ)、LP before cuts は 10.1 s で 0 ノード |
| germanrr | 1 | 根 LP 3.4、切除の終わり 21.6、発見法の終わり 55.2 | 46.5 s (1 手 18.6 s) | 回った: 8.9 s で 17 ノード (時間切れ、中の RENS 3 回も解なし) | 回った: 上限 85 s・500 ノード (終わりの行はログの 200 行の上限の外。解なし)。LP face のサブ MIP も 250 ノードで解なし |
| neos-3216931-puriri | 1 | 根 LP 22.6、根の切除が 120 秒で終わらず | (段に来ず) | 回らず | 回らず |
| neos-4532248-waihi | 1 | 根 LP 37.5、切除の終わり 108.3、発見法の終わり 120.1 | 3.4 s | 回らず (0.00 s) | 回ったが上限 0.00 s で 0 ノード |
| satellites2-40 | 1 | 根 LP 26.1、切除の終わり 87.0、発見法の終わり 120.0 | 0.00 s (残り時間 0) | 回らず | 回らず (根の発見法がまったく回らない) |

- 被約費用のサブ MIP は暫定解がないと動かない作り (`root reduced cost: none (0.00s)`) で、回ったのは germanrr だけ。HiGHS の L はこの 3 問 (cmflsp50・germanrr・puriri) の解の出どころ。
- cmflsp50-24-8-8 は根の切除に 90 秒余りを使い、根の発見法の予算が 1 手 9〜10 秒しか残らない。RENS は 1T では 0.5 s しかもらえず 0 ノードで終わる。
- neos-4532248-waihi・satellites2-40・neos-3216931-puriri (1T) は、根の LP と切除で時間を使い切り、根の発見法が実質回らない。HiGHS は J (Feasibility Jump) で、根の LP の前・途中に解を得ている (ours の 4T は PRECHAIN の FJ で解を持つ)。
- 時刻は詳しいログを出すぶん run.py の測りと少しずれる。
