# HiGHS v1.16.1 の木の中の暫定解の見つけ方 (コード読み, 2026-12-21)

対象: `/tmp/claude-0/s/757309694500/scratchpad/highs_src/highs/mip/` (以下、パスは `mip/` を省く)。
行番号はこのソースのもの。「推測」と書いたもの以外はコードで確かめた事実。

## 0. 前提 (1 スレッドのとき)

- ワーカー数 `getMaxNumWorkers()` は `parallel=off` かサブ MIP なら 1、ほかは `num_threads()` (HighsMipSolver.h:177-182)。1T ならワーカー 1 個。
- `parallelLockActive()` は `parallel_lock && hasMultipleWorkers()` (HighsMipSolverData.h:269-271)。1T では常に偽なので、発見法は `mipdata_` 側の乱数・統計を直接使う。
- 1 ワーカーのとき `maxNodesPerWorkerLim = 10000` (HighsMipSolver.cpp:501-503)、`nodeLim` も最初から 10000 (同:996)。`plungeLimit` は 100 (同:1031-1032 の引数)。

## 1. ノード処理の流れ (1T)

### 1.1 主ループ 1 周 (HighsMipSolver.cpp:997-1199)

1. 外部解の問い合わせ (997-1001)。
2. キューから 1 個取り出す (1014-1019)。初回 (根) は `popBestBoundNode`。以後は `prepareNodes` (660-690):
   - 1T で `numQueueLeaves - lastLbLeave >= 10` なら最良下界ノード (`popBestBoundNode`)、そうでなければ最良推定ノード (`popBestNode`)。
   - 最良推定で取ったノードが偶然「最良下界ノードと下界も domchg 数も同じ」なら `lastLbLeave` を更新 (682-685)。→ **最良下界ノードに戻るのは 10 回に 1 回** (取り出し回数で数える。ノード数ではない)。
3. `processNodes` → `processWorkerNodes` (869-979)。取り出した 1 ノードについて:
   1. `installNode` (883-884)。推定値が `upper_limit` 以上なら stall カウント (886-888, `mip_max_stall_nodes` 既定 ∞ なので実質無効, HighsOptions.h:1176)。
   2. 根以外は `evaluateNode` → 枝刈りなら次へ (889-897)、そうでなければ節点でのカット分離 `separate` (`mip_allow_cut_separation_at_nodes` 既定 true, HighsOptions.h:1328-1330) と基底の保存 (736-772, 903)。
   3. LP 反復の上限 `iterlimit = max(10000, 10*max(avgiter, avgrootlpiters), 1.5*firstrootlpiters)` (907-911)。
   4. 内側ループ (912-942):
      - **最初の 1 回だけ** (`considerHeuristics`, 878/920) 、`moreHeuristicsAllowed()` が真なら `runHeuristics` (913-919)。1T では `nodeLim == maxNodesPerWorkerLim` が常に真なので条件はこれと `getAllowHeuristics()` (毎周 true にされる, 656) だけ。
      - `dive(i, nodeLim)` (925, 851-867): 潜り 1 本。
      - この取り出しノードから数えた処理ノード数 `nodes_explored >= 100` なら抜ける (932-935)。
      - そうでなければ `backtrackPlunge` (936)。戻り先がなければ抜ける。
   5. 残った開ノードはすべて `stashOpenNodes` でキューへ (949, 760-803)。
4. 統計の反映 (1094-1096、ここで発見法の統計も `flushStatistics`)、暫定解の同期 (1106)、下界の更新、大域伝播と `pruneInfeasibleNodes` (1139-1148)、再出発の判定 (1184-1186)。

つまり **1 周 = 「キューから 1 ノード取り出し → (発見法を 1 回) → 深さ優先の plunge を約 100 ノード」**。

### 1.2 潜り (HighsSearch::dive, HighsSearch.cpp:1790-1805)

- `do { ++nnodes; evaluateNode(); 開でなければ終わり; branch(); } while` 。
- 止まるのは: ノードが開でなくなる (LP 実行不能・下界超え・整数解・`kSubOptimal`)、`nnodes >= nodeLim` (1T では 1 本あたり +10000, HighsMipSolver.cpp:853-855)、時間などの上限 (1797)。**深さの上限はない**。
- 子の片方へ進み、もう片方は `opensubtrees = 1` として nodestack に残る (HighsSearch.cpp:1496-1504)。

### 1.3 どちらの子から入るか (HighsSearch::branch, HighsSearch.cpp:1155-1333)

- 規則 `childselrule` は本体 MIP なら `kRootSol`、サブ MIP なら `kHybridInferenceCost` (HighsSearch.cpp:35-36)。RINS/RENS 内の探索も `setHeuristic(true)` で `kHybridInferenceCost` (HighsSearch.h:179-181)。
- **kRootSol (本体の木)** (1170-1211): x を分枝点、`r` を参照解を [floor x, ceil x] に切り詰めたものとして
  - `upPrio = (avgInferencesUp + ε)·(1 + (x − r))`、`downPrio = (avgInferencesDown + ε)·(1 + (r − x))`
  - `upPrio + ε >= downPrio` なら上の子、そうでなければ下の子 (同点は上)。ε は `small_matrix_value` (HighsMipSolverData.cpp:761)。
  - 参照解 `r`: その plunge の最初の分枝では**根の LP 解** `rootlpsol` (1188-1197, 1833-1835; 根の最終 LP 解は HighsMipSolverData.cpp:2514)。同時に `subrootsol` に今の LP 解を保存し (1186-1187)、以後その plunge の分枝では**plunge 開始ノードの LP 解**を使う (1175-1184)。`installNode` で `subrootsol` は空に戻る (878)。
  - つまり「推論数 (伝播で固定された数の平均) が多い向き」を、「LP 解が参照解から離れていく向き」で重みづけする。**暫定解も pseudocost (目的の増分) も使わない。**
- **kHybridInferenceCost** (1311-1332): `score = (1 + avgInferences) / pseudocost` を上下で比べ、大きい方 (同点は上)。
- 分枝候補が選べなかったときの予備 (1352-1425): 被約費用 (双対不可能なら目的係数) が許容差超えで**暫定解があれば** (`getCutoffBound() < ∞`) 費用が悪くなる向き、なければ推論数の多い向き、同点なら最近変えていない側の向き。

### 1.4 潜りの後に戻る先 (backtrackPlunge, HighsSearch.cpp:1614-1736)

- nodestack を下から上へ戻り、**一番深い未処理の兄弟** (opensubtrees == 1) を開く = plunge の中は純粋な深さ優先。
- 兄弟の下界 `nodelb = max(親の lower_bound, other_child_lb, 伝播後の目的下界)` (1686, 1710)。
  - `nodelb > cutoff (= upper_limit)` か伝播で実行不能なら刈る (1687-1708)。
  - `nodelb > optimality_limit` なら潜らずにキュー行き (`stashNodeToProcessed`) にして、さらに上へ戻る (1711-1719)。
- 推定値や最良下界との比較で plunge をやめる条件は**ない** (この版のコード上)。plunge をやめるのは「100 ノード超え」「戻る先がない」「`kSubOptimal`」(下記) だけ。
- `optimality_limit` は暫定解が見つかったとき `computeNewUpperLimit(obj, mip_abs_gap, mip_rel_gap)` (HighsMipSolverData.cpp:1778-1783, 633-672)。`mip_rel_gap` 既定 1e-4 (HighsOptions.h:1337)。暫定解がなければ `objective_bound` (既定 ∞, 同:804-805)。
- `evaluateNode` は、ノードの下界が `optimality_limit` を超えると `kSubOptimal` を返す (HighsSearch.cpp:889-890, 1092-1096)。すると `dive` ラムダが true を返して内側ループを抜け (HighsMipSolver.cpp:861-863, 925)、その plunge はそこで終わる。

### 1.5 ノード選択の基準 (HighsNodeQueue.cpp)

| 取り出し | キー (小さい順) | 行 |
|---|---|---|
| `popBestNode` (既定) | `(0.5·lower_bound + 0.5·estimate, −domchg 数, ノード番号)` → 同値なら深いノード優先 | 67-91, 388-394 |
| `popBestBoundNode` (10 回に 1 回) | `(lower_bound, domchg 数, estimate, ノード番号)` → 同値なら浅いノード | 44-65, 396-402 |

- `estimate = LP 目的値 + Σ_{分数整数列} min(psUp, psDown)` (HighsLpRelaxation.cpp:431-450)。pseudocost が 0 でも効くように `offset = feastol·max(|obj|,1)/整数列数` を入れる。暫定解は使わない。
- 下界が `optimality_limit` を超えるノードは「suboptimal 木」に入り、推定値 = ∞ として取り出し対象から外れる (192-199, 334-346)。`empty()` は suboptimal を除いた数で判定 (HighsNodeQueue.h:293-297)。`upper_limit` 以上は削除 (319-332, 348-357)。
- 深さそのものは同値時の順序にしか効かない。

## 2. 木の中で呼ばれる発見法

### 2.1 一覧 (木の中で呼ばれるかどうか)

| 手段 | 木の中 | 呼び出し箇所 |
|---|---|---|
| randomizedRounding | ○ (暫定解なしのときだけ) | HighsMipSolver.cpp:813-821 |
| RENS | ○ (RR の後もまだ暫定解なしのとき) | 同:822-831 |
| RINS | ○ (暫定解ありのとき) | 同:832-842 |
| ノード LP が整数 (T) / 強分枝の子 LP が整数 (B) / 自明丸め (S) | ○ (毎ノード) | HighsSearch.cpp:984-992, 606-612; HighsLpRelaxation.cpp:1532-1533, 1634-1679 |
| feasibility jump | × 根の前だけ | HighsMipSolver.cpp:245-256 |
| ziRound・shifting | × 根だけ (どちらも既定 off, HighsOptions.h:1312,1317) | HighsMipSolverData.cpp:2323-2329, 2518-2525, 2075, 2144 |
| centralRounding | × 根だけ | 同:2427, 2535 |
| rootReducedCost | × 根だけ | 同:2580-2585 |
| 根の RENS | × 根だけ (`rootlpsol` を使う) | 同:2611-2616 |
| feasibility pump | × 根で暫定解なし・本体のときだけ | 同:2644-2650 |

根の処理は再出発 (`goto restart`, HighsMipSolver.cpp:1186) のたびにもう一度走る。

### 2.2 呼ぶ条件と頻度

- 主ループ 1 周 (= キューからの取り出し 1 回) につき**最大 1 回**、plunge の最初 (最初の dive の前) に `runHeuristics` (HighsMipSolver.cpp:913-920)。根の周でも呼ばれる (`skip_separation` が真の周)。
- `runHeuristics` はまず `evaluateNode` をやり直し (797-798)、枝刈りされたら発見法は呼ばない (802-809)。
- 中身 (813-842): 暫定解なし → RR (`randomizedRounding`、ノード LP 解を使う) → まだなしなら RENS (ノード LP 解)。暫定解あり → RINS (ノード LP 解と暫定解)。
- 条件 `moreHeuristicsAllowed()` (HighsMipSolverData.cpp:674-736)。本体 MIP では `heuristic_effort = mip_heuristic_effort` (既定 0.05, HighsOptions.h:1283-1285; 代入は HighsMipSolverData.cpp:769):
  - **序盤** (`pruned_treeweight < 1e-3` かつ今回の run の葉 < 10 かつノード < 1000): `heur_iters < total_iters·0.05 + 10000` なら可、そうでなければ不可 (685-692)。
  - **以後**: まず `heur_iters < 100000 + (total − heur − sb)/2` (693-696)。満たせば
    `estim = heur / ((total − node_cur) + node_cur / max(0.01, ptw))` (node_cur = 今回の run のノード LP 反復, 700-713) を
    `max(0.375, min(ptw, 0.8)/0.8) · 0.05` と比べ、小さければ可 (723-731)。つまり許される割合は木の重み ptw に応じて 1.875% (ptw ≤ 0.3) から 5% (ptw ≥ 0.8) まで上がる。
  - `total_lp_iterations` には発見法の反復も含まれる (HighsPrimalHeuristics.cpp:1838-1839; HighsSearch.cpp:809-811)。
- 発見法の LP 反復の数え方: RINS/RENS の潜りの LP 反復 (`heur.getLocalLpIterations()`) と、サブ MIP の総 LP 反復に `((1−固定率)·整数列数 + 連続列数)/(全列数)` を掛けたもの (HighsPrimalHeuristics.cpp:234-247)。**RR の LP 解き直しの反復は数えていない** (1145-1190 に加算がない)。

### 2.3 RENS / RINS の手間の上限

共通 (HighsPrimalHeuristics.cpp:421-668, 670-961):
1. ノードの大域域から別の `HighsSearch heur` を作り、`determineTargetFixingRate` で目標固定率 `maxfixingrate` を決める (461, 712)。
2. 固定の潜り: RENS は LP 解の floor/ceil に区間を狭め (511-544)、足りなければ `calcFixVal` (根 LP 解から 0.4 以上離れた向き、そうでなければ目的が悪くなる向き、目的 0 なら四捨五入, 402-417) で分数列を固定 (546-617)。RINS は「ノード LP 解 = 暫定解」の列を固定 (794-843)。固定率が `minfixingrate = 0.25` (713) に届かなければ RENS 式の固定に切り替える (845-851)。各段の変化量合計が 0.5 で区切る (615, 906)。戻りは 10 回まで (505, 753)。
3. 固定率 < 0.1 なら潜りで深さ優先探索 `solveDepthFirst(10, 1000)` (戻り 10 回・1000 ノード, 635-645, 928-938, 419)。
4. そうでなければサブ MIP `solveSubMip(..., maxleaves=500, maxnodes=200 + num_nodes/20, stallnodes=12)` (654-659, 947-952; 1T では node_reduction_factor = 1)。サブ MIP は `mip_heuristic_effort = 0.8`、`mip_pscost_minreliable = 0`、対称性検出 off、`objective_bound = upper_limit`、`mip_rel_gap = 0`、`mip_abs_gap = feastol·max(gap, 1000)` (130-155)。
5. サブ MIP が解なしで終わった (ノード ≤ 1 で実行不能) とき `subMipShouldRetry` (43-66): `heur_iters + 今回 > 100000 + (total − heur − sb)/2` なら打ち切り。そうでなければ目標深さを今の深さ/2 (≤ 1 なら打ち切り)、`maxfixingrate` を半分にしてやり直す。

### 2.4 成功・失敗で何が変わるか

- 手間 (LP 反復の割合) の配分そのものは成功・失敗で変わらない。変わるのは**固定率**だけ (HighsPrimalHeuristics.cpp:274-299):
  - 既定 low = high = 0.6。
  - 実行不能の観測 (サブ MIP が infeasible, 254-256) があれば `high = 0.9·(平均の実行不能固定率)`、`low = min(0.6, high)`。
  - 成功の観測 (サブ MIP で `upper_limit` が下がった, 266-269) があれば `low = min(low, 0.9·平均成功固定率)`、`high = max(1.1·平均成功固定率, high)`。
  - 目標固定率 = 一様乱数 `[low, high]`。
- 暫定解が見つかると、次の周から RR・RENS をやめて RINS になる (HighsMipSolver.cpp:813-842)。

### 2.5 表の Src 列の文字 (HighsMipSolverData.h:44-69, HighsMipSolverData.cpp:90-160)

| 文字 | 手段 | 木の中で出る場所 |
|---|---|---|
| T | Evaluate node: 木のノード LP が整数 | HighsSearch.cpp:986-989 (根の LP なら HighsMipSolverData.cpp:2130-2133) |
| B | Branching: 強分枝の子 LP が整数 | HighsSearch.cpp:606-612 |
| S | Solve LP: LP の分数列がすべて片側ロックなしで、ロックの向きに丸めた点 | HighsLpRelaxation.cpp:1532-1533, 1634-1679 (木・根・発見法の LP どれでも) |
| H | Heuristic: RINS/RENS の中の探索 (`inheuristic`) で LP が整数 (T/B の代わり) | HighsSearch.cpp:988, 611 |
| L | Sub-MIP: RINS/RENS (根では rootReducedCost も) のサブ MIP の解 | HighsPrimalHeuristics.cpp:263 |
| R | Randomized rounding | HighsPrimalHeuristics.cpp:1187-1192 |
| J | Feasibility jump (根の前) | HighsFeasibilityJump.cpp:135 |
| C | Central rounding (根) | HighsPrimalHeuristics.cpp:1697-1705 |
| F | Feasibility pump (根) | 同:1654, 1683 |
| I | Shifting (根, 既定 off)。**S ではない** | 同:1447-1452 |
| Z | ZI round (根, 既定 off) | 同:1567 |
| U | 非有界の LP | HighsLpRelaxation.cpp:1382-1385 |
| X / Y | 利用者の解 / HiGHS の解 (外部解) | HighsMipSolverData.cpp:3032 ほか |
| P | 空の MIP | 同:1079 |
| z l u p | 自明な発見法 (0・下限・上限・自明点) | 同:275-276, 398 |

## 3. random_seed が効くところ (既定 0, HighsOptions.h:896)

| 場所 | 木の探索への効き方 | 行 |
|---|---|---|
| `HighsPrimalHeuristics::randgen` | RR の丸めのしきい値 `floor(x + U(0.1,0.9))` (両側ロックありの列だけ)、RINS/RENS の目標固定率 `U(low, high)` | HighsPrimalHeuristics.cpp:41, 1114-1124, 279-296 |
| LP ソルバの `random_seed` | 単体法の乱数 → ノード LP の解・基底 → 分枝・推定値に間接に効く | HighsLpRelaxation.cpp:187 |
| カット生成 | `random_seed + LP 反復数 + カット数` で初期化 | HighsCutGeneration.cpp:20-21, 41 |
| path・machine-sched 分離 | 分離の乱択 | HighsPathSeparator.h:35, HighsMachineSchedSeparator.h:65 |
| feasibility jump | 根の前だけ | HighsFeasibilityJump.cpp:35 |
| サブ MIP | オプションをそのまま写すので同じ seed (`submipoptions = *options_mip_`) | HighsPrimalHeuristics.cpp:107 |
| ワーカーの randgen | 多スレッドのときだけ使う (`seed + ワーカー番号`) | HighsMipWorker.cpp:25, HighsMipSolver.cpp:348-349 |
| presolve の probing・列挙 | 木の前 | presolve/HPresolveProbing.cpp:49, HPresolveEnumeration.cpp:156 |

効かないところ:
- **分枝変数の同点**: `selectBestScore` は「スコア差が feastol 以内なら上下のキュー内ノード数の釣り合いが良い方、さらに同じなら先に見た方」(HighsSearch.cpp:344-391)。候補の順は LP の分数列のハッシュ表の走査順 (HighsLpRelaxation.cpp:1511, 1625-1628) で、seed と無関係。
- **子の向き**: `kRootSol` は決定的 (同点は上)。`kRandom` の `HighsSearch::random` は既定 seed 0 のまま初期化されず (HighsSearch.h:40, util/HighsRandom.h:121)、しかも本体では使われない。
- **ノード選択**: キーの最後はノード番号で決定的。
- 節点のクリーク分離の乱数 (1T) は `cliquetable.getRandgen()` (HighsSeparation.cpp:115-116) で、これは seed 0 の既定構築 (HighsCliqueTable.h:143) で random_seed は入らない (初期化箇所が見当たらない)。
- 推測: 1T でも seed を変えると LP ソルバとカットの乱数経由で LP 解が変わり、分枝・推定値・plunge の形が全部変わる。直接の乱択は木の中では RR と固定率だけ。

## 4. 暫定解の有無で変わること

| 項目 | 暫定解なし | 暫定解あり | 行 |
|---|---|---|---|
| 木の中の発見法 | RR → (まだなしなら) RENS | RINS のみ | HighsMipSolver.cpp:813-842 |
| 発見法の頻度 | `moreHeuristicsAllowed` は暫定解に依存しない (木の中) | 同じ | HighsMipSolverData.cpp:674-736 |
| 根の発見法 | 根の各段は暫定解があっても `moreHeuristicsAllowed` が偽ならやめる。FP は暫定解なしのときだけ | | HighsMipSolverData.cpp:2578, 2608, 2644 |
| ノード選択のキー | 0.5·lb + 0.5·est (暫定解を使わない) | 同じ。ただし lb > optimality_limit のノードは選ばれない、lb ≥ upper_limit は削除 | HighsNodeQueue.cpp:84-89, 192-199, 319-357 |
| plunge の兄弟 | 常に潜る (`optimality_limit = ∞`) | 兄弟の lb > optimality_limit ならキューへ回す。cutoff を超えれば刈る | HighsSearch.cpp:1686-1720 |
| plunge の打ち切り | 100 ノード・戻り先なし | 加えて下界 > optimality_limit (`kSubOptimal`) で即打ち切り | HighsSearch.cpp:889-890, 1093-1096 |
| ノード評価 | 退化双対の計算のみ (`computeBasicDegenerateDuals(∞)`) | gap を使った退化双対 + 被約費用固定 (`propagateRedCost`)、伝播で変わればやり直し | HighsSearch.cpp:1003-1055 |
| 子の向き (kRootSol) | 変わらない | 変わらない | HighsSearch.cpp:1170-1211 |
| 予備の分枝の向き | 推論数 | 費用が悪くなる向き | HighsSearch.cpp:1384-1387 |
| 新しい暫定解の直後 | — | 大域伝播・根の被約費用固定・目的クリークの抽出・キューの `performBounding` | HighsMipSolverData.cpp:1790-1813 |

- 再出発の判定 (`checkRestart`) は gap の縮み具合を見る。暫定解がなければ `gapReduction = 1` 扱い (HighsMipSolver.cpp:557-562)。

## 5. 定数の一覧

| 値 | 意味 | 行 |
|---|---|---|
| 10 | 取り出し 10 回に 1 回は最良下界ノード | HighsMipSolver.cpp:669 |
| 100 | 1 回の取り出しあたりの plunge のノード数 (dive の後で判定) | 同:1032, 935 |
| 10000 | 1T の nodeLim (dive 1 本のノード上限にもなる) | 同:501-503, 853-855 |
| 0.5 / 0.5 | 推定値ノード選択の lb と estimate の重み | HighsNodeQueue.cpp:84-87 |
| 10000, 10×平均, 1.5×根の初回 | ノード LP の反復上限 | HighsMipSolver.cpp:907-911 |
| 0.05 | `mip_heuristic_effort` 既定 | HighsOptions.h:1285 |
| 1e-3 / 10 / 1000 / +10000 | 序盤判定 (ptw・葉・ノード) と序盤の反復の上乗せ | HighsMipSolverData.cpp:685-691 |
| 100000 + 残り/2 | 発見法・強分枝の反復の絶対上限 | 同:693-696; HighsPrimalHeuristics.cpp:50-54 |
| 0.3/0.8, 0.8, 0.01 | 割合の増え方と ptw の下限 | HighsMipSolverData.cpp:713, 723-725 |
| 0.6, 0.9, 1.1 | 固定率の既定と調整係数 | HighsPrimalHeuristics.cpp:276-293 |
| 0.25 | RINS の最低固定率 | 同:713 |
| 0.1 | これ未満の固定率ならサブ MIP でなく深さ優先 (10 戻り・1000 ノード) | 同:635, 928, 419 |
| 500 / 200+N/20 / 12 | サブ MIP の葉・ノード・stall 上限 | 同:657-659, 950-952 |
| 0.8 | サブ MIP の `mip_heuristic_effort` | 同:155 |
| 10 | RINS/RENS の固定潜りの戻り回数 | 同:505, 753 |
| 0.4 | calcFixVal の「根から離れる」しきい値 | 同:407-410 |
| 0.1〜0.9 | RR の丸めのしきい値の乱数範囲 | 同:1124 |
| 8 | pseudocost の信頼に要る観測数 (`mip_pscost_minreliable`) | HighsOptions.h:1257-1260 |
| 100000 + 残り/2、再出発 ≤ 2 回なら /4 | 強分枝の反復上限 | HighsSearch.cpp:1118-1122 |
| 10.0 | LP 退化度がこれ以上なら強分枝しない | 同:1136 |
