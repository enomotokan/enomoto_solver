# PRESOLINC: 前処理の終わり・根の LP の前後・根の終わりに暫定解があるか (enomoto と HiGHS 1.16.1、2026-12-12)

HEAD5 の依頼 (利用者の承認あり)。木に入る前のどの段で暫定解を持っているかを、240 問 × 2 ソルバー × 1T・4T で数える。

> **暫定 (2026-12-12): ours の段の印に 2 つの欠陥が見つかった。下の表の ours の B・C は正しい比べになっていない (7 節)。**
> 1. ours の `root_end` は根の切除のループの終わり (separation.rs の record_root_bound の後) に置いたが、根の発見法 (丸め・RENS・被約費用のサブ MIP など、
>    solver.rs の ROOTCAP h の後) はその後に回る。打ち切りは `root_end` の 0.2 秒後なので、ours の C は「根の発見法の前」。HiGHS の C (Expl. = 0) は
>    根の発見法 (L・R・C) を含むので、C は ours に不利な比べになっている。
> 2. 段の印は最初の 1 回だけ記録するので、主の求解の前に小さな別の求解 (行 0 の根 LP、0 反復) が走ると、その時刻が `presolve_end`・`root_lp` に
>    入る。`root_lp` と `presolve_end` の差が 1 ms 未満の ours の行が 21 (academictimetablesmall・seymour1・ns1830653 など)。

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

## 3. 結果: 段ごとに解がある問題の数 (240 問)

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

## 4. 根の終わりに片方だけが解を持つ問題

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

## 5. HiGHS だけの組で、ours の根でサブ MIP・RENS が回ったか (subdiag.py)

未実施。`subdiag.py` も `root_end` で打ち切るので、1 の欠陥のため根の発見法の行が取れない (academictimetablesmall 1T で確かめた:
ログは `root_end` の後に「ROOTCAP h: root heuristics budget …」「root heuristic simple rounding: none」… と続いたところで切れている)。
印を直した版で回し直す。

## 7. 欠陥と直し方 (案)

- 根の発見法の後、木に入る直前 (solver.rs の「after the root heuristics」の root_lcg_tick の後) に `root_heur_end` の印を足し、打ち切りをそこにする。
- 段の印を主の求解 (成分に分けた小さな求解・前処理の中の求解でないもの) に限る。
- 直した版で ours の 2 腕 (480 回) だけ回し直す (HiGHS の 2 腕はそのまま使える)。

## 6. 注意

- HiGHS の A は、ログに前処理の終わりの時点の解の行がないので、前処理だけで解けたときしか数えられない (J は B に入る)。A で HiGHS を ours と比べるのは公平でない。
- ours は `root_end` で打ち切り、HiGHS は `mip_max_nodes = 1` で止めたので、C は「木の 1 ノード目に入る前」の比べ。
- 種は 1 つだけ。4T は時刻で揺れるので、境目の問題 (根の終わりの直前に見つかるもの) は種で入れ替わりうる。
