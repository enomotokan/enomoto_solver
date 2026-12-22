# noinc: 600 秒で暫定解のない問題の原因と直し方の案 (2026-12-21〜22、HNG2)

HEAD5 の依頼 (利用者の依頼から)。試作はせず、原因と直し方の案まで。コードは変えていない (診断の腕は既存のつまみだけ)。

- 条件: 1T・600 秒・`OPENBLAS_NUM_THREADS=1`・highspy 1.16.1。同じ (問題, 種) の腕は同じ台。drop_caches なし。
- 版: この台は 61db1664e のビルド (計測の間は作り直していない。`res.jsonl` の `src` は push の merge で進んだ作業木の HEAD を指すが、解き手は同じ)。
  GGo5・Gzxc は 2455d2edd、Gkoa は先端のビルド (台ごとに腕どうしを同じ版で比べる)。
- 途中でコンテナが 1 回再起動した (CPU は同じ型、Xeon 2.10GHz・4 コア)。
- 台本: `run.py` (本計測と診断の腕)、`solve_dumps.py` (書き出した根のサブ MIP の解き比べ)、`ana.py` (ログの要約)。
- 結果: `res.jsonl` (この台)、`res_dumps.jsonl`、`res_ggo5*.jsonl`・`res_gzxc*.jsonl`・`res_gkoa.jsonl` (ほかの台)。ログは `logs*/` (全体)。

## 1. 本計測 (600 秒、HiGHS 1T と当方 1T 種 1〜3・4T 種 1)

| 問題 | HiGHS 1T (最初の解の出所・時刻) | 当方 1T 種 1 / 2 / 3 | 当方 4T 種 1 |
|---|---|---|---|
| csched007 | 353 (T ノードの評価、48 s) | なし / 448 (274 s) / なし | 351 (27 s) |
| germanrr | 4.763e7 (L 根のサブ MIP、69 s) | なし / なし / 4.773e7 (70 s、根の局所探索) | 4.797e7 (6 s、Local-MIP) |
| cmflsp50-24-8-8 | 5.721e7 (L、13 s) | なし / 5.758e7 (86 s、根の RENS) / なし | 5.679e7 (107 s、根のダイビング) |
| irish-electricity | 3.752e6 (C 中心丸め、53 s) | なし / なし / なし | 6.575e6 (91 s) |
| bab2 | -356575 (L、537 s) | なし / なし / なし | なし |

- 運と本当の失敗: irish・bab2 は 1T で 3 種とも解なし (本当の失敗)。csched007・germanrr・cmflsp50 は 3 種のうち 1 種だけ解 (当たり外れ)。
- HiGHS の最初の解は、木の中の R・RENS ではなく、根の L (3 問)・根の C (1 問)・木のノードの LP (1 問)。
  FVQq の「暫定解がない間に木の中でサブ MIP を回す」の差は、この 5 問の最初の解の説明にはならない。
- 当方で暫定解がない間に木の中のサブ MIP を回さない条件は、FVQq の `analysis/treeinc_20261222/ours_tree.md` 2.1 節 d (ALNS-CP は暫定解があるときだけ)。

## 2. 原因の型

| 型 | 中身 | 問題 | 確かめ |
|---|---|---|---|
| B | 木の潜りを 100 ノードで途中で止める (HiGHS の写し違い) | 5 問とも (csched007 が主) | 3 節 |
| A1 | 根のサブ MIP の中で FJ + Local-MIP が回らない | germanrr | 4.2 節 |
| A2 | 根のサブ MIP の根のカットが長く、中の入れ子の RENS に枠が渡らない (+ 入れ子の枠が狭い) | cmflsp50 | 4.3〜4.4 節 |
| C | 内点からの丸め (HiGHS の central rounding に当たる) が、根の LP の重さの門で回らない | irish・bab2 | 5 節 (門を外しても解は出ない) |
| 固定 | RENS の固定の選び方そのもので解がない | germanrr sub2 | 4.1 節 (件数のみ) |

bab2 は 1T で HiGHS も 537 s にやっと解を出す問題で、当方は根 (前処理・根の LP 66 s・根の発見法 113 s) だけで 317 s かかる。

## 3. 型 B: 木の潜りの打ち切り

- 当方の `DFSBB=2` は `dfsbb_budget_ok` (`ENOMOTO_T_MIP_HGS_PLUNGE_NODES` = 100、solver.rs 25060) を潜りの途中の子ごとに見て、潜りそのものを 100 ノードで止める。
  HiGHS v1.16.1 の 1 ワーカーの dive の上限は nodeLim = 10000 で実際は葉まで潜り、100 (plungeLimit) は潜り終えた後に兄弟へ戻るかの判断だけ
  (HighsMipSolver.cpp 851-936、HighsSearch.cpp 1790)。経緯: treeclose_20261114.md 9.37 節で HiGHS を写したときの写し違い。
- csched007 1T 種 1: 潜り 2219 本のうち 2207 本が上限で打ち切り、葉は 12 本 (底の深さ平均 89.8)。germanrr 89 本・cmflsp50 67 本も全部打ち切り。
- 診断の腕 plunge (`HGS_PLUNGE_NODES=10000` + `PLUNGE_DEPTH_MAX=10000`、兄弟へ戻る判断の上限も外れる): csched007 1T で 3 種とも解
  (62・39・49 s → 367・363・351。HiGHS 48 s → 353)。下界は種 2・3 で 305・300 (既定 311・310)。
- 直し: Eug が `ENOMOTO_MIP_PLUNGEDEEP` で試作 (利用者の承認済み)。

## 4. 型 A: 根のサブ MIP が解に届かない

### 4.1 書き出した根のサブ MIP の解き比べ (120 s、`dump/`・`res_dumps.jsonl`)

| サブ問題 | 当方のサブ MIP として | HiGHS 1T | 当方の外側の求解 |
|---|---|---|---|
| germanrr sub0 (根の被約費用) | 0 ノードで時間切れ | 29 s に解 | 2.2 s に解 (前処理の FJ + Local-MIP) |
| germanrr sub1 (LP face) | 実行不能 | 実行不能 | 実行不能 |
| germanrr sub2 (根の RENS 80%) | 250 ノードで解なし | 解なし (3012 ノード) | 解なし (7069 ノード) |
| cmflsp50 sub0 (根の RENS) | 0 ノードで時間切れ | 12.7 s に解 (中のサブ MIP) | 17.3 s に解 (中の根の RENS) |
| cmflsp50 sub1 (カット前の RENS) | 0 ノードで時間切れ | 6.8 s に解 (中のサブ MIP) | 71 s に解 |

固定は悪くなく (germanrr sub2 を除く)、差は「サブ MIP を解く力」。

### 4.2 A1 (germanrr): サブ MIP の中で FJ + Local-MIP が回らない

- 外側の求解で `ENOMOTO_MIP_PRECHAIN=0` にすると、sub0 は 120 s で解なし。2.2 s の解は前処理の 1 スレッドの FJ + Local-MIP (PRECHAIN L) だけから出ていた。
- 既存の試作 `ENOMOTO_MIP_SUBFJ=1` (サブ MIP の前に固定した境界のまま FJ + Local-MIP): germanrr 1T で解の出た種が 1/3 → 3/3
  (50918370・50344079・49663949。種 3 は既定 47727517 より悪い)。
- ただし hsfast 8.3 で悪くなった 3 問 (subfjcmp、1T 種 1〜3) では 3 問とも悪くなり、理由は運ではなく手間:

  | 問題 | 既定 (種 1/2/3) | SUBFJ (種 1/2/3) | SUBFJ の回数 (受け入れ) | SUBFJ の秒 | 根の発見法の終わり (既定 → SUBFJ) |
  |---|---|---|---|---|---|
  | neos-3118745-obra | 255 (最適 127 s) / 256 / 256 | 262 / 261 / 262 | 18・14・14 (各 1) | 328・344・395 | 0.5 s → 316〜382 s |
  | neos-595904 | 67143 / 67193 / 69615 | なし / 67396 / 80034 | 5・13・9 (0・0・1) | 421・441・415 | 20〜29 s → 428〜452 s |
  | neos-4805882-barwon | 3040 / 3040 / 3010 | 8770 / 7146 / 3455 | 13・13・11 (0) | 392・435・405 | 31〜46 s → 414〜462 s |

  SUBFJ は 600 s の 55〜74% を使い、受け入れは 9 問・回のうち計 4 回。(neos-3118745-obra の既定の種 1 は、計測中に重い git log が重なったので回し直した値。)
- 案 (決め打ちにしない): FJ + Local-MIP の一切れを、サブ MIP ごとではなく 1 つの貯えから配る。貯えは根の発見法の枠の内側に置く。
  一切れの手間は PRECHAIN の 1T と同じく「直前の一切れ × θ」、θ は固定の型ごとの成果 (解が出た・出ない) の Beta 分布から引く (Thompson)。
  前処理した部分問題の上で回す形も候補 (外側の求解は 1.3 s の窓で解、SUBFJ は縮める前の問題で 1 回 36〜53 s)。

### 4.3 A2 (cmflsp50): サブ MIP の根のカットと入れ子の RENS の枠

- サブ MIP の根のカット: 既定の `ENOMOTO_MIP_SUBMIP_HIGHS` (-s) の `c` が、サブ MIP の根のカットを親と同じ 25 ラウンド・停滞 10 回・サブ MIP の時間の 5 割にする
  (separation.rs 2563-2569。「HiGHS は親の設定を引き継ぐ」という読み)。HiGHS 1.16.1 は submip なら maxSepaRounds = 5・停滞 3 回
  (HighsMipSolverData.cpp 2204・2383)。写し違いの 2 件目。
  - cmflsp50 の根の RENS のサブ MIP (自由な整数列 289) は根のカットを 12 ラウンド (13.4 s、後半は 1 カットずつ伸びほぼ 0) 回し、手間の期限で 0 ノード。
- 入れ子の RENS の枠 (heuristics.rs 3243-3254): ノード上限 500 × `SUBMIP_RENS_NODES_MULT` 0.1 = 50、時間 = 親の残りの `SUBMIP_RENS_TIME_FRAC` 0.15・
  最大 `SUBMIP_RENS_TIME_MAX` 3 s、やり直し 4 回。HiGHS は入れ子も外と同じ solveSubMip (ノード 200 + 親のノード数/20、葉 500、停滞 12、時間は全体の残り)。
  - 経緯: `analysis/submip_20261024.md` (SUBMIP_HIGHS の h) で入り、値はコードの注によると 30n20b8 で決めた (枠が広いと深さ 1 の 1 回が 2.6〜4.4 s で外側の 20 s を使い切った)。
    どの計測の値かは記録に残っていない。
- 診断の腕 (cmflsp50 1T、600 s)

  | 種 | 既定 | nestv (-sc) | nestwide0 (枠だけ) | nestwide (-sc + 枠) |
  |---|---|---|---|---|
  | 1 | なし | なし (入れ子 50 ノードで止まる) | なし (親が 0 ノード) | 5.7503e7 (113 s に最初) |
  | 2 | 5.7584e7 | — | なし | 5.7782e7 |
  | 3 | なし | — | なし | 5.7399e7 |

  入れ子の RENS (115 列) は 64 ノード目に解。50 の上限に 14 ノード足りなかった。両方 (カットを短く + 入れ子の枠) が要る。
- 3 つの枠の切り分け (Gkoa、先端 3e35871ba のビルド、cmflsp50 1T 種 1、`res_gkoa.jsonl`): nestwide から 1 つずつ既定に戻すと、
  ノード上限を戻した nw_noN だけ解なし。時間の割合を戻した nw_noF (110 s に初解 → 5.7482e7)・時間の最大を戻した nw_noM (118 s → 5.7482e7) は解あり
  (ours は解なし、nestwide は 121 s → 5.7530e7)。効いているのはノード上限 (`SUBMIP_RENS_NODES_MULT` 0.1)。
- germanrr・bab2 (Gkoa、種 1〜3): ours・nestwide0・nestwide で解の出た数は同じ (germanrr 1/3、bab2 0/3)。germanrr は A1 の型なので入れ子の枠では変わらない。
- subcut (-sc) だけ: 解なしの 3 問 (germanrr・cmflsp50・bab2) は解なしのまま。サブ MIP の効く・根の解が弱い 15 問 (GGo5 8 問・Gzxc 7 問) × 種 1〜3 では、
  解けた数は同じ (GGo5 15/24 対 15/24、Gzxc 全問同じ)、秒・最初の解の時刻もばらつきの中。弱くした様子はない。
- 枠を決めた 30n20b8 (最適までの秒、種 1〜3): 既定 177.8・256.4・324.2 (和 758.4)、nestwide0 186.6・227.9・315.5 (730.0)、nestwide 211.4・189.1・249.8 (650.3)。
  手間は膨らまない。
- 根の解が弱い 6 問 × 種 1〜3 (GGo5: unitcal_7・air05・dano3_5・doon、`res_ggo5n.jsonl`。Gzxc: satellites2-60-fs・neos-873061、`res_gzxc_n.jsonl`):
  広げた腕は効かず、手間も膨らまない (サブ MIP の秒の割合は 3 腕でほぼ同じ)。
  - 解けた数 (GGo5 の 12 回): ours 5、nestwide0 4、nestwide 4。差は dano3_5 種 2 だけ (ours が 596 s で最適、2 腕は 600 s で打ち切り、値は同じ)。
  - air05 の秒: 種 1 は 71 / 89 / 83、種 2・3 は 49 / 49 / 47・53 / 54 / 51 で揺れの範囲。unitcal_7 種 2 は 375 / 354 / 493。
  - Gzxc の 2 問は、最後の値の差が種ごとに入れ替わる (nestwide が neos-873061 種 2 で良く、種 3 で悪い。nestwide0 が satellites2-60-fs 種 3 で悪い)。
- 入れ子のサブ MIP の枠は TICKS の `s` で手間の期限で止まるので、決定的な枠への直しは要らない。

### 4.4 案 (A2、決め打ちにしない)

- サブ MIP の根のカットは HiGHS と同じ形 (submip では `c` を使わない) に戻す。GcYE の「伸びが手間に見合うかで止める」形は外側の根でも見込みがなく作らないことになった
  (GcYE の返事、2026-12-22)。取るならサブ MIP ごとに取り直す。
- 入れ子の RENS の上限は HiGHS と同じ (ノード 200 + 親のノード数/20、葉 500) を起点にし、親のサブ MIP の残りの手間を、まだ試していない入れ子の発見法に
  それぞれの成果 (解を出した回 / 回、Beta の事前) で配る。やり直しは使い残しを繰り越す。

## 5. 型 C: 内点からの丸め (irish・bab2)

- 根の LP が予算 (0.05 × 600 = 30 s) を超えると、ROOTCAP `k` の門で内点からの丸めを始めない (heur_ipm.rs 107-121)。irish 61.8 手間 s、bab2 51.1。
- centralrnd_20261212 の B の組 (`CENTRALRND=gl` + `IPMRND_GRACE=1` + `IPM_MODE=1`) を診断の腕 crnd で回すと、丸めは回る (irish: 内点 1・丸めた点 2、bab2: 5) が解は出ない。
  12-12 の irish 107 s の解は今の版では再現しない。HiGHS は線上の点を幾つも試す。差は試す点の数か丸め方 (未確かめ)。

## 6. 効かなかった腕

- rootsub (`T1ROOTSUB=1`、根のサブ MIP の期限を残りまで): 4 問とも解なし。0 ノードで止まらなくなるが解に届かず、bab2・irish は木に入るのが 479 s・312 s に遅れる。
- subcutrs (-sc + T1ROOTSUB): 3 問とも解なし。
- subfjcut (SUBFJ + -sc): germanrr は subfj と同じ値、cmflsp50 は 3 種とも解なし (SUBFJ に 34〜42 s × 3 本を取られる)。

## 7. (A)・(B) の直しで解が出るようになる問題の数 (1T、5 問 × 種 1〜3、既定で解なしの回)

| 直し | 解なしの回が解ありになった | 確かめた腕 |
|---|---|---|
| B (潜りを葉まで) | csched007 2/2 | plunge (純粋な深さ優先に近い。案そのものは Eug の試作) |
| A1 (SUBFJ) | germanrr 2/2 | subfj |
| A2 (サブ MIP のカット + 入れ子の枠) | cmflsp50 2/2 | nestwide |
| C | 0 (irish・bab2) | crnd |

bab2・irish は、ここまでの腕ではどれも解が出ない。germanrr・bab2 の nestwide は Gkoa が測っている。

## 8. 未了

- Gkoa: nestabl (cmflsp50 種 1 で枠を 1 つずつ外す) と nestcmp (germanrr・bab2 × 種 1〜3)。
- GGo5・Gzxc: 根の解が弱い 6 問の種 2・3。
- この台: subfjcmp の残り (neos-595904・barwon)、FJLCG1T=gp (5 問)。

## P58 1T の比べ (nestwide、HEAD5 の依頼 2026-12-22、FKBv)

- 版 ec7f03d696、1T・300 秒・種 1、P58 全 58 問。作業表は jobs_p58nw.json、台本は run_p58.py、結果は res_p58nw_FKBv.jsonl、ログは logs_p58/。
- 腕: p58_def (既定) と p58_nestwide。p58_nestwide の環境変数は次の 4 つ (HNG2 に確かめた。SUBMIP_VERBOSE は解き方を変えないので外した)。
  - ENOMOTO_MIP_SUBMIP_HIGHS=-sc
  - ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT=1
  - ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC=1
  - ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX=1e9
- これらの値は診断用で、直し方の案そのもの (HiGHS と同じ上限を起点にして、残りの手間を成果で配る形) ではない。
