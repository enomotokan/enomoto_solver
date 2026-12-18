# 構造を利用する MIP 主ヒューリスティクス カタログ (調査メモ)

作成: 2026-12-18 / 調査のみ (どのリポジトリにも変更なし)

対象: 初期可行解の探索と incumbent 改善のために、問題の特殊構造を使う primal heuristic。
各表の列:

- **手法** / **一行要約** / **出典** (論文・年、またはソルバのファイル・文書)
- **必要な構造情報** (clique table、行クラス、ブロック分解、時間添字 など)
- **LP**: ルート LP 解が必要か (◯=不要、△=あれば使う/なくても動く、×=必要)
- **検出方法**: presolve 後の行・列から、固定閾値なしで構造を見つける方法の案

凡例: 「出典確認」欄に *(要確認)* とあるものは書誌情報を一次資料で確認していない。

---

## 0. まとめ (先に結論)

- **HiGHS 1.16 には構造専用の primal heuristic はない。** 汎用の手法 (trivial、Feasibility Jump、RENS/RINS、rootReducedCost、randomized rounding、shifting、ZI round、feasibility pump、central rounding) だけである。構造の情報は clique table と lock 数を経由して間接的に使われる (変数の並び順、sub-MIP への clique table の引き継ぎ、伝播)。`clique()` ヒューリスティクスは `#if 0` で無効になっている。
- **SCIP 10 で構造 (分解) を明示的に使うもの**: `heur_padm.c` (連結変数を持つ分解)、`heur_dps.c` (連結制約を持つ分解)、`heur_dks.c` (decomposition kernel search)、`heur_gins.c` (分解ラベルによる rolling horizon)、`heur_trustregion.c` (Benders 分解)。グラフ・含意構造を使うもの: `heur_clique.c`、`heur_vbounds.c`、`heur_gins.c` (変数・制約グラフ)。PADM/DPS/DKS は **ユーザが与える分解 (`SCIP_DECOMP`)** が前提で、SCIP 本体は分解を自動検出しない (自動検出は GCG の役目)。
- LP を使わない構造利用ヒューリスティクスとして有望なのは、clique 分割による固定 + 伝播 (heur_clique)、変数境界グラフのトポロジカル順の固定 (heur_vbounds)、ブロックごとの独立求解 / PADM / DPS、時間添字の relax-and-fix (LP 不要版)、CFT 型の Lagrange (部分勾配のみで LP 不要)、貪欲法 (FFD、GAP の MTHG、施設配置の ADD/DROP)。

---

## 1. ソルバ実装の現状

### 1.1 HiGHS 1.16 (`/home/user/highs_src/HiGHS/highs/mip/`)

| ヒューリスティクス | 場所 | 構造専用か | LP | 備考 |
|---|---|---|---|---|
| trivial (zero / lower / upper / lock 点) | `HighsMipSolverData.cpp` `trivialHeuristics()` | いいえ | ◯ | 解の出所の表示は `z,l,u,p` |
| Feasibility Jump | `HighsFeasibilityJump.cpp` + `feasibilityjump.hh` (外部コード) | いいえ (重み付き違反の局所探索) | ◯ | ルート LP の前に実行。option `mip_heuristic_run_feasibility_jump` (既定 true) |
| RENS | `HighsPrimalHeuristics.cpp` `RENS()` | いいえ | × | sub-MIP に clique table / implications を引き継ぐ (`clqtableinit`, `implicinit`) |
| RINS | 同 `RINS()` | いいえ | × (LP + incumbent) | |
| rootReducedCost | 同 `rootReducedCost()` | いいえ | × | lurking bound (被約費用) で固定 |
| randomizedRounding / shifting / ziRound / linesearchRounding / centralRounding | 同 | いいえ | × | shifting と ziRound は既定 off |
| feasibilityPump | 同 `feasibilityPump()` | いいえ | × | |
| clique | 同 `clique()` | clique 専用 | ◯ | **`#if 0` で無効** (1716–1784 行) |

構造情報の間接利用:
- `setupIntCols()`: 整数変数を lock 数の積、次に clique 含意数 (`cliquetable.getNumImplications(c,0/1)`) の積の順に並べる。この順で dive や固定を行う。
- `HighsImplications`: 変数上界/下界 (VUB/VLB) と置換を保持するが、それを使う専用ヒューリスティクスはない。
- 固定率 (`determineTargetFixingRate`) は観測した成功・失敗から適応的に決めている (固定閾値ではない)。この考え方は構造検出にも使える。

### 1.2 SCIP 10 (`src/scip/heur_*.c`, github.com/scipopt/scip master)

構造を使う、または構造との関係が深いものを抜粋した。`HEUR_FREQ` は既定値 (-1=既定 off、0=ルートのみ)。

| ファイル | HEUR_DESC (原文) | 使う構造 | LP | 既定 FREQ / TIMING |
|---|---|---|---|---|
| `heur_padm.c` | penalty alternating direction method primal heuristic | ユーザ分解 (**連結変数のみ**)。連結変数をブロックごとに複製し、差にペナルティを課して交互に解く | ◯ | 0 / BEFORENODE\|AFTERNODE |
| `heur_dps.c` | primal heuristic for decomposable MIPs (dynamic partition search) | ユーザ分解 (**連結制約のみ**)。連結制約の右辺をブロックに分け、スラックのペナルティ λ で分割を更新 | ◯ | -1 / BEFORENODE\|AFTERNODE |
| `heur_dks.c` | decomposition kernel search | ユーザ分解。ブロック × 変数型ごとに kernel/bucket を作る | × (被約費用で並べる) | -1 / AFTERLPNODE |
| `heur_gins.c` | gins works on k-neighborhood in a variable-constraint graph | 変数・制約の 2 部グラフ上の距離。`usedecomp=TRUE` でユーザ分解のブロックを近傍として使い、rolling horizon (`overlap`) | ◯ (incumbent 必要) | 10 / AFTERNODE |
| `heur_clique.c` | LNS heuristic using a clique partition to restrict the search neighborhood | clique table → clique 分割。各 clique の 1 変数を 1 に固定して伝播し、残りを sub-MIP で解く | ◯ | 0 / BEFORENODE |
| `heur_vbounds.c` | LNS heuristic uses the variable lower and upper bounds ... | 変数境界グラフ (VLB/VUB) のトポロジカル順で固定 + 伝播 | ◯ | 0 / BEFORENODE |
| `heur_locks.c` | fixes variables based on their rounding locks | lock 数 (被覆・詰め込み行で有効) | ◯ | 0 / BEFORENODE |
| `heur_shiftandpropagate.c` | Pre-root heuristic ... propagation | 行ごとの shift + 伝播 | ◯ | 0 / BEFORENODE |
| `heur_feasjump.c` | feasibility jump | 汎用 (Luteberget & Sartor 2023) | ◯ | 0 / BEFOREPRESOL\|BEFORENODE |
| `heur_trivial.c` | start heuristic which tries some trivial solutions | なし | ◯ | 0 |
| `heur_indicator.c` | ... values for indicator variables | indicator 制約 (indicator + 連続変数のみの問題) | 部分解 + LP | 1 / DURINGLPLOOP |
| `heur_indicatordiving.c` | fixes indicator variables controlling semicontinuous variables | 半連続変数を制御する indicator | × | |
| `heur_twoopt.c` | flipping pairs of variables | 同じ行に現れる 2 変数を同時に動かす (割当・partition 型で有効) | ◯ (incumbent) | -1 |
| `heur_oneopt.c` | 1-opt | 単一変数 | ◯ (incumbent) | |
| `heur_trivialnegation.c` | negate solution entries if an objective coefficient changes the sign | 再最適化用 | ◯ | |
| `heur_ofins.c` | objective function induced neighborhood search (reoptimization) | 再最適化用 | ◯ | |
| `heur_dualval.c` | primal heuristic using dual values | 汎用 (LP/NLP 双対で順位付け) | × | -1 |
| `heur_zirounding.c` | ... taking row slacks and bounds into account | 汎用 | × | |
| `heur_proximity.c` | auxiliary proximity objective | 汎用 (Fischetti & Monaci 2014) | ◯ (incumbent) | |
| `heur_multistart.c` | multistart for (non)convex MINLPs | MINLP | | |
| `heur_feaspump.c` | objective feasibility pump 2.0 | 汎用 (伝播込み FP 2.0) | × | |
| `heur_conflictdiving.c` | fixings w.r.t. conflict locks | 汎用 | × | |
| `heur_alns.c` / `heur_scheduler.c` | adaptive LNS / LNS + diving のスケジューラ | 汎用 (bandit)。**分解ラベルは使わない** (ソース中に "decomp" の記述なし) | × | 20 / -1 |
| `heur_lpface.c` | searches the optimal LP face inside a sub-MIP | 汎用 | × | |
| `heur_trustregion.c` | LNS heuristic for Benders' decomposition based on trust region methods | Benders 分解 (2 段階確率計画) | × | |
| `heur_undercover.c` | sub-CIP determined by a set covering approach | MINLP (非線形項を固定する被覆) | △ | |
| `heur_octane.c` | for pure {0;1}-problems (Balas et al.) | 純 0-1 | × | |

**SCIP の分解データ構造** (`type_dcmp.h`, `scip_dcmp.h`):
- 変数と制約にブロックラベル (整数) を付ける。特別ラベルは `SCIP_DECOMP_LINKVAR = -1`、`SCIP_DECOMP_LINKCONS = -2`。
- API: `SCIPcreateDecomp`, `SCIPaddDecomp`, `SCIPgetDecomps`, `SCIPcomputeDecompConsLabels` (変数ラベルから制約ラベルを導く)、`SCIPcomputeDecompVarsLabels` (逆)、`SCIPassignDecompLinkConss`、`SCIPcomputeDecompStats`、`SCIPhasConsOnlyLinkVars`。
- 分解は `.dec` ファイル等でユーザが与える。PADM は連結変数型、DPS は連結制約型の分解を要求する。GINS は分解があれば使い、なければ無作為選択に戻る (`useselfallback`)。

### 1.3 GCG (github.com/scipopt/gcg, `src/gcg/heur_*.c`)

Dantzig-Wolfe 分解 (自動検出あり) の上で動くヒューリスティクス:

| ファイル | 内容 |
|---|---|
| `heur_restmaster.c` | 主問題の列の一部を 0 に固定する restricted master LNS |
| `heur_xpcrossover.c` / `heur_xprins.c` | 端点 (extreme point) crossover / 端点 RINS。ブロック解の組合せで近傍を作る |
| `heur_setcover.c` | 主問題に Caprara-Fischetti-Toth (1999) の被覆ヒューリスティクスを適用 |
| `heur_greedycolsel.c` / `heur_relaxcolsel.c` | 列を貪欲に選ぶ / 主 LP 解を有望な方向に丸める |
| `heur_ipcolgen.c` | 修正した pricing 問題を使う destroy & repair |
| `heur_gcgrens.c`, `heur_mastercoefdiving.c`, `heur_origdiving.c` など | 元空間・主空間での RENS/diving |

### 1.4 Gurobi / CPLEX (公開文書)

| 機能 | 内容 | 構造との関係 | 出典 |
|---|---|---|---|
| Gurobi NoRel heuristic | 緩和を解かずに可行解を探す (`NoRelHeurTime` / `NoRelHeurWork`)。既定 off。v13 で `NoRelHeurSolutions`、v14 で木探索版 `NoRelTreeHeur` (MIPFocus=1 で自動 on) | 汎用。LP 不要 | Gurobi Reference Manual: NoRelHeurTime; Gurobi support 記事 "How do I use the No Relaxation (NoRel) heuristic" |
| Gurobi partition heuristic | 変数属性 `Partition` (正の値=そのブロックの sub-MIP、0=全 sub-MIP、-1=除外 (既定)) を **ユーザが** 設定すると動く LNS。`PartitionPlace` (ビット: 16=ルート前, 8/4=カットループの開始・終了, 2=ノード, 1=終了時, 既定 15) | ユーザ分解による incumbent 改善 (GINS/DPS の改善版にあたる) | Gurobi Reference Manual: Partition, PartitionPlace |
| Gurobi MIPFocus=1 | 可行解の発見を優先 | 汎用 | Gurobi Reference Manual |
| CPLEX solution polishing | incumbent 群に進化計算 (突然変異・交叉) + sub-MIP を適用 | 汎用 | Rothberg (2007) "An evolutionary algorithm for polishing mixed integer programming solutions", INFORMS JoC 19(4) |

構造ごとの専用ヒューリスティクスについて、商用ソルバは公開文書にほとんど書いていない。

---

## 2. MIPLIB 2017 制約分類 (行パターン定義)

出典: MIPLIB 2017 の "statistics" ページ (miplib.zib.de/statistics.html)、Gleixner et al. (2021) "MIPLIB 2017", Math. Prog. Comp. 13:443–490。

**規則**: 各行は、下の順で **最初に一致した (最も特殊な) クラス** に 1 つだけ割り当てる。一致を調べるとき、2 値変数 x は 1−x̄ に置き換えてよい (負係数の 2 値変数も、補変数にすれば set packing や cardinality などになりうる)。

| # | クラス | 行パターン |
|---|---|---|
| 1 | Empty | 変数を含まない |
| 2 | Free | 有限の辺 (lhs/rhs) がない |
| 3 | Singleton | 変数が 1 つだけ |
| 4 | Aggregation | a x + b y = c |
| 5 | Precedence | a x − a y ≤ b (x と y は同じ型) |
| 6 | Variable Bound | a x + b y ≤ c, x ∈ {0,1} |
| 7 | Set Partitioning | Σ x_i = 1, x_i ∈ {0,1} |
| 8 | Set Packing | Σ x_i ≤ 1, x_i ∈ {0,1} |
| 9 | Set Covering | Σ x_i ≥ 1, x_i ∈ {0,1} |
| 10 | Cardinality | Σ x_i = k, x_i ∈ {0,1}, k ≥ 2 |
| 11 | Invariant Knapsack | Σ x_i ≤ b, x_i ∈ {0,1}, b ∈ ℕ, b ≥ 2 |
| 12 | Equation Knapsack | Σ a_i x_i = b, x_i ∈ {0,1}, b ∈ ℕ, b ≥ 2 |
| 13 | Bin Packing | Σ a_i x_i + a x ≤ a, x, x_i ∈ {0,1}, a ∈ ℕ, a ≥ 2 |
| 14 | Knapsack | Σ a_k x_k ≤ b, x_k ∈ {0,1}, b ∈ ℕ, b ≥ 2 |
| 15 | Integer Knapsack | Σ a_k x_k ≤ b, x_k ∈ ℤ, b ∈ ℕ |
| 16 | Mixed Binary | Σ a_k x_k + Σ p_j s_j {≤,=} b, x_k ∈ {0,1}, s_j 連続 |
| 17 | General Linear | 上記のどれでもない |

実装上の注意:
- ≥ の行は −1 倍して ≤ にしてから調べる。2 辺の行 (ranged) と等式は、両側をそれぞれ調べる (MIPLIB の公開スクリプトの詳細は *(要確認)*)。
- Bin Packing は「容量 a の箱を使う 2 値変数 x の係数が −a」の形 (Σ a_i x_i ≤ a·y を移項したもの) で、施設配置の容量行もこの形になる。
- Variable Bound (2 変数で一方が 2 値) は施設配置の x_ij ≤ y_i、固定費ネットワークの f_a ≤ u_a y_a、big-M の indicator 化の手がかりになる。Precedence は、スケジューリングの S_j ≥ S_i + p_i と、時間的に隣り合う変数の結合の手がかりになる。

---

## 3. 構造の検出 (固定閾値を使わない方針)

構造ごとの表の「検出方法」欄で共通に使う道具:

1. **行クラスの構成比**: 上の 17 クラスで presolve 後の行を分類し、ベクトル (クラスごとの行数の割合、非零の割合) を作る。「SPP の割合 > 50%」のような固定閾値を置く代わりに、(a) 構成比の argmax (支配的クラス)、(b) 目的関数に現れる変数がどのクラスの行に現れるか、(c) あるクラスの行だけで全変数を覆えるか (cover 判定)、という **相対的・論理的** な基準を使う。
2. **連結行の除去と連結成分**: 制約の hypergraph (行=超辺) から連結行の候補を除き、残りの連結成分をブロックとする。連結行の選び方は、閾値ではなく次の基準を使う。
   - 行クラスの違い (例: 割当行と容量行のように、クラスが変わる境目の行の集合を連結候補にする)
   - 除いたときの成分数の増え方が最大になる行集合 (貪欲に、成分数 × 均一性の目的が改善しなくなるまで除く)
   - modularity 最大化 (community detection) の結果。ブロック数を事前に決めなくてよい: Khaniyev, Elhedhli, Erenay (2018) "Structure detection in mixed-integer programs", INFORMS JoC 30(3):570–587 (粒度・ブロックサイズの均一性・ブロックの同型性を評価する goodness 指標)
   - hypergraph 分割 (Bergner et al. 2015 "Automatic Dantzig–Wolfe reformulation of mixed integer programs", Math. Prog. 149:391–424。GCG の detector 群)
   - 分解を使うべきかの判定: Kruber, Lübbecke, Parmentier (2017) "Learning when to use a decomposition", CPAIOR
   - 一般 DW 分解の実験: Gamrath & Lübbecke (2010) "Experiments with a generic Dantzig-Wolfe decomposition for integer programs", SEA
3. **同型ブロック**: 各ブロックの (行クラス列、係数の多重集合、目的係数の多重集合) をハッシュして比べる。同じハッシュのブロックが多いほど DW や対称性の利用に向く。
4. **時間添字 (順序) の復元**: 変数名は使わない (presolve で失われることがある)。
   - 在庫の均衡行 s_{t-1} + x_t − s_t = d_t: 連続変数 s が「ちょうど 2 本の等式行に係数 +1 と −1 で現れる」ことから、行の **鎖 (パス)** グラフができる。鎖の位置がそのまま時間添字になる。
   - Precedence 行 (S_j − S_i ≥ p_i) の DAG をトポロジカルソートする。
   - 時間添字型スケジューリング: 列を並べ替えると、容量行の支持集合が **区間** (連続 1 の性質) になる。PQ-tree などで連続 1 の順序が見つかれば、時間軸がある。
   - 同じ形の行のグループ (行の「署名」が同じ) が T 個ずつ繰り返されれば、T を期間数の候補にする。
5. **clique / 含意**: clique table (presolve の set packing / partition と、2 値変数どうしの含意) と、変数境界グラフ (VLB/VUB) を使う。
6. **割合ではなく被覆で判定**: 例: 「すべての 2 値変数が、ちょうど 1 本の set partitioning 行に属する」なら割当型 (GAP など)。この判定には閾値が不要。

---

## 4. 構造別カタログ

### 4.1 集合被覆・分割・詰め込み (乗務員、鉄道: rail01, rail02, air04 など)

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| Chvátal 貪欲 | 「費用 / 新たに覆う行数」が最小の列を繰り返し選ぶ | Chvátal (1979) Math. OR 4(3) | SC 行 | ◯ | SC 行が支配的。またはすべての 2 値変数が SC 行にだけ正係数で現れる |
| Lagrange ヒューリスティクス (Beasley) | SC 行を Lagrange 緩和し、部分勾配法で乗数を更新。被約費用で貪欲に被覆し、冗長な列を除く | Beasley (1990) "A Lagrangian heuristic for set-covering problems", Naval Res. Logist. 37 | SC 行 | ◯ (部分勾配のみ) | 同上 |
| CFT | Lagrange 乗数 + 部分勾配による価格付け (core 問題の縮小) + 変数固定 + 貪欲 + 改良。大規模鉄道 SC の定番 | Caprara, Fischetti, Toth (1999) "A heuristic method for the set covering problem", Oper. Res. 47(5)。GCG `heur_setcover.c` に実装あり | SC 行 (rail 系) | ◯ | rail01/rail02 のような純 SC (目的は列費用、行はすべて SC) |
| 3-flip 近傍局所探索 | 1〜3 列の入れ替えで被覆を保ちつつ改善 | Yagiura, Kishida, Ibaraki (2006) "A 3-flip neighborhood local search for the set covering problem", EJOR 172 | SC 行 | ◯ | 同上 |
| SPP 用 Lagrange / 固定 | 分割行の Lagrange 緩和と、列の固定 + 伝播。air04 のような SPP は可行化自体が難しい | Atamtürk, Nemhauser, Savelsbergh (1995) "A combined Lagrangian, linear programming and implication heuristic for large-scale set partitioning problems", J. Heuristics 1 | SPP 行 + clique 含意 | △ | SPP 行が支配的 (air04/air05、乗務員ペアリング) |
| clique 分割 LNS | clique 分割の各 clique で 1 変数を 1 に固定し、伝播後に sub-MIP | SCIP `heur_clique.c`; Gamrath, Berthold, Heinz, Winkler (2017) "Structure-based primal heuristics for mixed integer programming", Optimization in the Real World (Math. for Industry 13), pp.37–53 (ZIB-Report 15-26) | clique table | ◯ | SPP/SP 行 (clique 行) が多い。clique table の辺の数が 2 値変数の数に比べて多い |
| lock 固定 | 一方向の lock しかない変数をその向きに固定 (SC では 1 に固定すると可行) | SCIP `heur_locks.c` (同上の論文) | lock 数 | ◯ | SC/SP 行が支配的 |
| twoopt | 同じ行に現れる 2 変数を同時に入れ替え | SCIP `heur_twoopt.c` | 行の共有 | ◯ (incumbent) | SPP (割当) |
| Feasibility Jump / Local-MIP | 重み付き違反の局所探索。SC/SPP に強い | Luteberget & Sartor (2023) MPC 15:365–388; Lin, Zou, Cai (2024) CP (LIPIcs 307, 論文19); 雑誌版 Lin, Zou, Lin, Cai (2025) Artif. Intell. 348 | なし (汎用) | ◯ | — |

### 4.2 割当・一般化割当 (GAP; bab2, bab5 型)

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| MTHG (regret 貪欲) | 各ジョブの「最良と 2 番目のエージェントの差 (regret)」が大きい順に割り当て、その後 1 個ずつ移して改善 | Martello & Toth (1981) "An algorithm for the generalized assignment problem", Oper. Res. '81; Martello & Toth (1990) *Knapsack Problems* (書籍) | 割当行 (SPP) + 容量行 (knapsack) | ◯ | 各 2 値変数が **ちょうど 1 本の SPP 行と 1 本の knapsack 行** に属する (二重被覆の判定。閾値不要) |
| Lagrange 緩和 + 修復 | 割当行を緩和するとエージェントごとの knapsack に分かれる。それを解いて重複・未割当を修復 | Fisher, Jaikumar, Van Wassenhove (1986) Manage. Sci. 32; Jörnsten & Näsberg (1986) EJOR | 同上 | ◯ | 同上。容量行を除くと SPP 行ごとの成分になる |
| ejection chain + tabu | shift/swap と放出連鎖の近傍。容量違反にペナルティを適応的にかける | Yagiura, Ibaraki, Glover (2004) "An ejection chain approach for the generalized assignment problem", INFORMS JoC 16(2) | 同上 | ◯ | 同上 |
| path relinking | エリート解の間をつなぐ | Yagiura, Ibaraki, Glover (2006) EJOR 169 | 同上 | ◯ | 同上 |
| エージェント単位の LNS | 一部のエージェントの割当だけを自由にして sub-MIP | 一般的な LNS。Gurobi `Partition` 属性、SCIP `heur_gins.c` (分解ラベル) を使って実現可能 | 容量行=ブロック | ◯ (incumbent) | 容量行 (knapsack/bin packing クラス) をブロックの核にする |
| 純割当 (容量なし) | 割当問題そのものはハンガリー法・auction で厳密に解ける | Kuhn (1955); Bertsekas (1988) | 2 部の SPP | ◯ | 各変数がちょうど 2 本の SPP 行に属する (2 部グラフの完全マッチング) |

### 4.3 施設配置 (容量付き / 容量なし)

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| ADD / DROP 貪欲 | 施設を 1 つずつ開く (閉じる) 貪欲。割当は最安の施設に | Kuehn & Hamburger (1963) Manage. Sci. 9 (ADD); Feldman, Lehrer, Ray (1966) Manage. Sci. 12 (DROP) | 開設変数 y、割当変数 x、VB 行 x_ij ≤ y_i | ◯ | VB 行 (x ≤ y) が多く、y が目的に固定費として現れる。顧客ごとの SPP/需要行 |
| DUALOC (双対上昇) | UFL の双対上昇で主解を作る | Erlenkotter (1978) Oper. Res. 26 | 同上 (UFL) | ◯ | 容量行がない UFL |
| Lagrange ヒューリスティクス | 需要行 (または容量行) を緩和し、施設ごとに分かれた問題を解いて修復 | Beasley (1993) "Lagrangean heuristics for location problems", EJOR 65; Cornuéjols, Sridharan, Thizy (1991) EJOR 50 | 同上 + 容量行 (bin packing クラス Σ d_j x_ij ≤ u_i y_i) | ◯ | MIPLIB の Bin Packing クラスの行がそのまま容量行になる |
| Kernel search | LP で有望な施設を kernel に入れ、残りを bucket に分けて順に sub-MIP | Guastaroba & Speranza (2012) "Kernel search for the capacitated facility location problem", J. Heuristics 18 | 開設変数の集合 | × (LP 値・被約費用で並べる) | 同上 |
| 開設パターンの局所探索 + 輸送問題 | y を固定すれば残りは輸送 LP (CFLP) | 標準的な手法 (例: Jacobsen 1983 EJOR 12 の比較) | 同上 | LP を部分問題でのみ使う | y を固定すると残りが連続のネットワーク行になる |
| vbounds 固定 | VLB/VUB グラフの順で y を先に固定し、伝播 | SCIP `heur_vbounds.c` | VB 行 | ◯ | VB 行が多い |

### 4.4 ロットサイズ・生産計画 (多期間; cmflsp など)

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| Relax-and-fix (時間分解) | 期間を窓に分け、前の窓は整数を固定、今の窓は整数、後の窓は緩和 (または除去) して順に解く | Dillenberger, Escudero, Wollensak, Zhang (1994) EJOR 75; Stadtler (2003) Oper. Res. 51 ("internally rolling schedules with lot-sizing windows"); Pochet & Wolsey (2006) *Production Planning by Mixed Integer Programming* | 時間添字 (期間ごとの変数分割) | 窓ごとの sub-MIP。後の窓を**除去**すれば LP 不要 | 在庫の均衡行の鎖 (§3-4)。段取り変数の VB 行 x_t ≤ M y_t |
| Fix-and-optimize | 解全体を固定し、(製品・期間・資源) の部分集合だけ 2 値変数を自由にした sub-MIP を巡回して解く | Helber & Sahling (2010) "A fix-and-optimize approach for the multi-level capacitated lot sizing problem", IJPE 123(2) | 製品・期間・機械の添字 | ◯ (incumbent が必要。初期解は relax-and-fix で作る) | 鎖 (期間) と、同じ署名の行グループ (製品) の 2 方向で分割 |
| 時間窓分解 / 区間ヒューリスティクス | 重なりのある時間区間を順に最適化 | Federgruen, Meissner, Tzur (2007) "Progressive interval heuristics for multi-item capacitated lot-sizing problems", Oper. Res. 55(3) | 時間添字 | sub-MIP | 同上 |
| 多段階 big-bucket 用 | 生産量の境界を使う relax-and-fix + fix-and-optimize の組合せ | Akartunalı & Miller (2009) "A heuristic approach for big bucket multi-level production planning problems", EJOR 193 | 時間 + BOM 構造 | △ | 同上 + Precedence/Aggregation 行 (BOM) |
| GINS rolling horizon | 分解ラベル (期間) で近傍を作り、重なり (`overlap`) をとりながら順に LNS | SCIP `heur_gins.c` (`usedecomp`, `usedecomprollhorizon`) | 分解ラベル | ◯ (incumbent) | 鎖からブロックラベル (=期間) を作って渡す |

cmflsp (capacitated multi-family lot sizing) の場合: 均衡行 (Aggregation/Mixed Binary)、段取りの VB 行、期間ごとの容量行 (Mixed Binary) がある。期間の順序は均衡行の鎖から復元できる。

### 4.5 スケジューリング (時間添字型 / big-M 選言型)

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| 時間添字: α-point / LP 順の list scheduling | LP 解の各ジョブの累積が α に達する時刻の順に並べ、貪欲に配置 | Savelsbergh, Uma, Wein (2005) "An experimental study of LP-based approximation algorithms for scheduling problems", INFORMS JoC 17(1) | ジョブごとの SPP 行 Σ_t x_jt = 1、時間の容量行 | × | 各 2 値変数がちょうど 1 本の SPP 行 (ジョブ) に属し、容量行の支持集合が時間の**区間**になる (連続 1 の性質) |
| 時間添字: 時間窓の relax-and-fix / rolling horizon | 早い時間帯から固定 | §4.4 と同じ (relax-and-fix) | 時間添字 | △ | 同上 |
| 時間添字: bucket 化 / 粗い時間格子 | 粗い時間刻みの問題を解き、細かい問題の初期解にする | Boland, Clement, Waterer (2016) "A bucket indexed formulation for nonpreemptive single machine scheduling problems", INFORMS JoC 28(1) *(初期解の使い方は要確認)* | 時間添字 | △ | 同上 |
| big-M 選言型: 順序の貪欲 (SGS) | 選言の 2 値変数を、優先規則 (例: 最早開始) で決めた順序に合わせて固定。残りは連続の Precedence 行で開始時刻が決まる | Kolisch (1996) "Serial and parallel resource-constrained project scheduling methods revisited", EJOR 90 | 選言の組 (2 本の行が同じ 2 つの開始時刻と、y / 1−y を共有) | ◯ | 2 本の行が同じ連続変数の組 (S_i, S_j) と同じ 2 値変数を逆符号の大きな係数で含む (big-M の対)。Precedence 行の DAG |
| big-M: 機械ごとの LNS | 一部の機械 (または時間帯) の順序変数だけ自由にする | Ku & Beck (2016) "Mixed integer programming models for job shop scheduling: a computational analysis", C&OR 73 (モデル比較); LNS 一般 | 機械=選言の組がつくる clique 状の集まり | ◯ (incumbent) | 選言の組のグラフの連結成分 (機械) |
| vbounds / precedence 伝播 | 変数境界グラフ (S_j ≥ S_i + p) の順に固定 | SCIP `heur_vbounds.c` | Precedence/VB 行 | ◯ | Precedence クラスの行 |
| makespan の 2 分探索 | 目標値 C を固定した可行性問題を解く (§4.8 と同じ) | — | min-max | ◯ | §4.8 |

### 4.6 ネットワークフロー / 多品種流 / 固定費ネットワーク設計

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| Slope scaling | 固定費を線形化した費用 (c + F/前回の流量) でフロー LP を繰り返し解き、使った枝を開く | Kim & Pardalos (1999) "A solution approach to the fixed charge network flow problem using a dynamic slope scaling procedure", ORL 24; Crainic, Gendron, Hernu (2004) J. Heuristics 10 (+ Lagrange 摂動、長期記憶) | 流量保存行、設計の VB 行 f_a ≤ u_a y_a | フロー LP (ルートの MIP LP ではない) | 各連続変数がちょうど 2 本の等式行に +1/−1 で現れる (ネットワーク行列) + VB 行 |
| 反復 LP + slope scaling の matheuristic | | Gendron, Hanafi, Todosijević (2018) EJOR 268 | 同上 | × | 同上 |
| capacity scaling | 容量を少しずつ縮めて使わない枝を閉じる | Katayama, Chen, Kubo (2009) C&OR 36 | 同上 | × | 同上 |
| cycle-based 近傍の tabu | 閉路に沿ってフローを動かし、開く枝を入れ替える | Ghamlouche, Crainic, Gendreau (2003) Oper. Res. 51 | 同上 | △ | 同上 |
| 品種ごとの最短路 / 逐次割当 | 品種ごとに (固定費を償却した費用で) 最短路を求めて流す | 古典的な構成法 | 品種ごとの流量保存ブロック | ◯ | 共有容量行 (連結行) を除くと品種ごとの成分に分かれる → §4.9 の分解手法も使える |
| 純ネットワーク部分 | 整数性が保存されるので、ネットワーク単体法で整数解が出る | 古典 | ネットワーク行列 | — | 行列の各列が +1/−1 をちょうど 1 つずつ持つ (行の符号反転を許して) |

### 4.7 ナップサック / 多重ナップサック / ビンパッキング

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| 比率貪欲 (Dantzig) | 価値/重みの順に詰める | Dantzig (1957); Martello & Toth (1990) 書籍 | knapsack 行 | ◯ | 目的に現れる 2 値変数が knapsack 行にだけ現れる |
| 多重ナップサック MTHM | 貪欲 + 入れ替え改善 | Martello & Toth (1981) "Heuristic algorithms for the multiple knapsack problem", Computing 27 | 箱ごとの knapsack 行 + 品目ごとの SP 行 | ◯ | 各変数が 1 本の SP 行 (品目) と 1 本の knapsack 行 (箱) に属する |
| FFD / BFD | 大きい順に、最初に (最もきつく) 入る箱へ入れる | Johnson (1974) "Fast algorithms for bin packing", JCSS 8; Johnson et al. (1974) SIAM J. Comput. 3 | 割当 SPP 行 + bin packing 行 (Σ a_i x_ib ≤ C y_b) | ◯ | MIPLIB の Bin Packing クラスの行 + 品目ごとの SPP 行。箱の同型 (対称) ブロック |
| 多次元ナップサックの kernel search | LP 解で kernel を作り、bucket を順に加えて sub-MIP | Angelelli, Mansini, Speranza (2010) "Kernel search: a general heuristic for the multi-dimensional knapsack problem", C&OR 37(11) | 2 値変数のみ | × | knapsack 行が支配的な純 0-1 |
| 適応 kernel search (一般 MILP) | 難しさに応じて kernel の大きさを適応 | Guastaroba, Savelsbergh, Speranza (2017) "Adaptive kernel search: a heuristic for solving mixed integer linear programs", EJOR 263(3) | 汎用 | × | — |
| 列生成で作った列の貪欲選択 | パターン列から貪欲・丸めで選ぶ | GCG `heur_greedycolsel.c`, `heur_relaxcolsel.c` | DW 主問題 | 主 LP | §4.9 |

### 4.8 Min-max (ボトルネック) 目的

典型形: min z, s.t. z ≥ a_k^T x (k=1..K)。z は目的にだけ現れ、各行に係数 +1 で 1 回ずつ現れる。

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| 閾値の 2 分探索 | z ≤ C を固定した可行性問題 (FJ などで解く) を C について 2 分探索 | Edmonds & Fulkerson (1970) "Bottleneck extrema", JCT 8 (ボトルネック問題の閾値法) | z 変数と「z ≥ 式」の行 | ◯ | 目的が連続 (または整数) 変数 1 つで、その変数が ≥ 側に係数 1 で多くの行に現れ、他の行には現れない |
| 和の代理目的 → 評価 | Σ_k a_k^T x (または log-sum-exp) を最小化して初期解を作り、max で評価 | 一般的な手法 | 同上 | ◯ | 同上 |
| 臨界行に集中した局所探索 | max を達成している行の変数だけ動かす (FJ の重みを臨界行に集中) | Feasibility Jump の重み付けの応用 (提案) | 同上 | ◯ | 同上 |
| 目的の固定と下げ | incumbent の z* に対し z ≤ z*−δ を課して再探索 (proximity の特殊形) | Fischetti & Monaci (2014) "Proximity search for 0-1 mixed-integer convex programming", J. Heuristics 20; SCIP `heur_proximity.c` | z | ◯ (incumbent) | 同上 |

注意: min-max 形の LP 緩和は弱く、z が多くの行と結びつくため、LP の丸めはうまくいかないことが多い。LP 不要の手法が向いている。

### 4.9 ブロック角構造 (分解に基づく LNS, DW ヒューリスティクス)

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| PADM | 連結変数をブロックごとに複製し、差のペナルティを課したブロック sub-MIP を交互に解く。一致しなければペナルティを増やす | Geißler, Morsi, Schewe, Schmidt (2017) "Penalty alternating direction methods for mixed-integer optimization: a new view on feasibility pumps", SIAM J. Optim. 27(3); Schewe, Schmidt, Weninger (2020) "A decomposition heuristic for mixed-integer supply chain problems", ORL 48; SCIP `heur_padm.c` | 連結**変数**型の分解 | ◯ | 連結変数を除くと成分に分かれる (列方向の分解。行を除く代わりに列を除く hypergraph) |
| DPS (dynamic partition search) | 連結制約の右辺をブロックに配分し、スラックのペナルティで配分を更新 | Halbig, Göß, Weninger (2023) "Exploiting user-supplied decompositions inside heuristics", Optimization Online (2023/06) (後に雑誌掲載 *(書誌要確認)*); SCIP `heur_dps.c` | 連結**制約**型の分解 | ◯ | 連結行を除いた成分 (§3-2) |
| Decomposition kernel search (DKS) | ブロック × 変数型ごとに kernel/bucket を作った多段の kernel search | 同上 (Halbig, Göß, Weninger 2023); SCIP `heur_dks.c` | 分解 | × (被約費用で並べる) | 同上 |
| GINS (分解ラベル) | ブロックを近傍とし、rolling horizon で順に LNS | Gamrath et al. の系譜 (SCIP `heur_gins.c`, Hendel) | 分解ラベル (任意) | ◯ (incumbent) | 同上 |
| ブロックを独立に解いて連結行を修復 | 連結行を除いて各ブロックを解き、連結行の違反を FJ や修復ヒューリスティクスで直す | 一般的。SCIP `heur_repair.c` (修復) | 分解 | ◯ | 同上 |
| Gurobi partition heuristic | ユーザが付けた `Partition` 番号ごとに sub-MIP を解く改善 LNS | Gurobi Reference Manual (Partition, PartitionPlace) | ユーザ分解 | — | ユーザ指定 (自動検出なし) |
| DW 主問題のヒューリスティクス | restricted master、端点 crossover/RINS、主 LP の diving | GCG `heur_restmaster.c`, `heur_xpcrossover.c`, `heur_xprins.c`; Joncour, Michel, Sadykov, Sverdlov, Vanderbeck (2010) "Column generation based primal heuristics", ENDM 36; Sadykov, Vanderbeck, Pessoa, Tahiri, Uchoa (2019) "Primal heuristics for branch and price: the assets of diving methods", INFORMS JoC 31(2) | DW 分解 + 列生成 | × (主 LP) | GCG の detector (Bergner et al. 2015) |
| 構造駆動 fix-and-propagate | 構造 (clique、変数境界、ブロック) の順に固定して伝播し、残りを sub-MIP | Gamrath, Berthold, Heinz, Winkler (2017) (§4.1 と同じ) | clique/VB | ◯ | §3-5 |

### 4.10 グラフ彩色 / クリーク / 独立集合 / 頂点被覆

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| DSATUR | 飽和度 (隣接する色の数) 最大の頂点から最小の色を塗る | Brélaz (1979) "New methods to color the vertices of a graph", CACM 22 | 彩色の割当形 (頂点ごとの SPP 行 Σ_c x_vc = 1、辺ごとの SP 行 x_uc + x_vc ≤ w_c) | ◯ | 2 値変数が (頂点, 色) の 2 添字。SPP 行 (頂点) と、2 変数 + 色変数の SP/VB 行。色ブロックが互いに同型 (対称性が強い) |
| TabuCol | 色数 k を固定し、衝突数を tabu 探索で減らす | Hertz & de Werra (1987) Computing 39 | 同上 | ◯ | 同上 |
| 独立集合 / clique の貪欲 | 最小次数 (最大次数) の頂点から選ぶ | 古典 | 衝突グラフ (= clique table) | ◯ | 2 変数の SP 行 (辺) のみ + 目的が重み |
| 頂点被覆の局所探索 | NuMVC など | Cai, Su, Luo, Sattar (2013) "NuMVC", JAIR 46 | 2 変数の SC 行 x_u + x_v ≥ 1 | ◯ | 2 変数の SC 行が支配的 |
| 最大マッチングによる 2 近似 | 極大マッチングの両端点をとる | 古典 (Gavril, 1974) | 同上 | ◯ | 同上 |
| clique table を使った汎用手法 | HiGHS の clique table / SCIP `heur_clique.c` | §1 | clique table | ◯ | §3-5 |

### 4.11 2 段階確率計画

| 手法 | 一行要約 | 出典 | 必要な構造情報 | LP | 検出方法 |
|---|---|---|---|---|---|
| Progressive hedging (ヒューリスティクスとして) | シナリオごとの部分問題を、非予測性 (第 1 段階変数の一致) にペナルティをかけて解く。整数版は収束保証なし。変数固定・slamming で終わらせる | Rockafellar & Wets (1991) Math. OR 16; Løkketangen & Woodruff (1996) J. Heuristics 2; Watson & Woodruff (2011) "Progressive hedging innovations for a class of stochastic mixed-integer resource allocation problems", Comput. Manag. Sci. 8 | 第 1 段階変数 (= 連結変数)、シナリオブロック | ◯ | 連結**変数**を除くと、同型 (係数パターンが同じで右辺・目的だけ違う) のブロックに分かれる → PADM と同じ構造 (PH は PADM の特殊形とみなせる) |
| Scenario decomposition (Ahmed) | 各シナリオを独立に解き、得た第 1 段階解を全シナリオで評価して上界を作る | Ahmed (2013) "A scenario decomposition algorithm for 0–1 stochastic programs", ORL 41 | 同上 | ◯ | 同上 |
| 平均値問題 / 代表シナリオ | 期待値シナリオ 1 本で第 1 段階を決め、第 2 段階を各シナリオで解く | 古典 (Birge & Louveaux 書籍) | 同上 | ◯ | 同上 |
| Dual decomposition | 非予測性の Lagrange 緩和。部分問題の解を丸めて可行化 | Carøe & Schultz (1999) ORL 24 | 同上 | ◯ | 同上 |
| Benders 用 trust region LNS | | SCIP `heur_trustregion.c` | Benders 分解 | × | 同上 |

### 4.12 その他の重要な構造

| 構造 | 手法 | 出典 | LP | 検出方法 |
|---|---|---|---|---|
| SOS1/SOS2・半連続 | indicator/半連続を制御する変数だけで dive・固定。半連続 x ∈ {0} ∪ [l,u] は (x=0) と (x≥l) の 2 択 | SCIP `heur_indicatordiving.c`, `heur_indicator.c` | × / 部分解 | VB 行の対 (l·y ≤ x ≤ u·y) |
| indicator を多く含む (big-M) | indicator の 2 値変数だけ固定し、残りは LP で解く (indicator + 連続のみの問題で強い) | SCIP `heur_indicator.c` (Pfetsch) | 部分解 + LP | Mixed Binary 行のうち、1 本の 2 値変数に大きな係数 (M) がつく行。M の大きさは**その行の他の係数・変数の範囲との比**で判断 (固定閾値ではなく、伝播で得た活動範囲と一致するか) |
| 等式の基数制約 (Cardinality Σx = k) | k 個を選ぶ swap 局所探索 (twoopt と同じ形)。選んだ数を保つ移動だけを使う | SCIP `heur_twoopt.c`; Local-MIP の移動演算子 | ◯ | MIPLIB Cardinality クラス |
| 変数境界の連鎖 | 変数境界グラフのトポロジカル順の固定 + 伝播 | SCIP `heur_vbounds.c` | ◯ | VB/Precedence 行 |
| Kernel search (一般) | LP の値と被約費用で変数を kernel と bucket に分ける | Angelelli, Mansini, Speranza (2010, 2012 "Kernel search: a new heuristic framework for portfolio selection", Comput. Optim. Appl. 51); Guastaroba et al. (2017) | × | — |
| 構造を考慮した feasibility pump | (1) 伝播込み FP: Fischetti & Salvagnin (2009) "Feasibility pump 2.0", MPC 1 (SCIP `heur_feaspump.c`)。(2) PADM は FP の一般化 (Geißler et al. 2017)。(3) ブロック分解した FP (ブロックごとの丸め) | 論文参照 | × (FP) / ◯ (PADM) | §3 |
| LP 不要の汎用局所探索 | Feasibility Jump (HiGHS/SCIP に実装)、Local-MIP、ViolationLS (CP-SAT 内) | Luteberget & Sartor (2023); Lin, Zou, Cai (2024/2025); Davies, Didier, Perron (2024) "ViolationLS: constraint-based local search in CP-SAT", CPAIOR 2024 | ◯ | — (構造を問わない。構造に合わせた移動 (swap, 基数を保つ移動) を加えると強くなる) |
| 汎用 LNS 群 | RINS (Danna, Rothberg, Le Pape 2005 Math. Prog. 102)、Local branching (Fischetti & Lodi 2003 Math. Prog. 98)、RENS (Berthold 2014 MPC 6)、proximity (Fischetti & Monaci 2014)、polishing (Rothberg 2007) | 論文参照 | 一部 × | — |

---

## 5. 実装に向けたメモ (調査から言えること)

1. **LP を使わない構造利用ヒューリスティクスで、汎用ソルバ (HiGHS) にないもの**: clique 分割による固定 + 伝播 (SCIP heur_clique)、変数境界の順の固定 (heur_vbounds)、lock 固定 (heur_locks)、分解ブロックごとの独立求解 + 連結行の修復、PADM/DPS。
2. **分類の第一歩**: MIPLIB の 17 クラスで行を分類する。そのうえで「各 2 値変数が属する行クラスの組」(例: {SPP, knapsack} → GAP、{SPP, bin packing} → ビンパッキング/CFLP、{SC のみ} → 被覆) を数える。これは閾値なしの「被覆」判定で、問題の型をかなり絞り込める。
3. **時間構造**: 均衡行の鎖と Precedence DAG から期間・順序を復元できれば、relax-and-fix / fix-and-optimize / GINS rolling horizon が使える。
4. **分解**: SCIP の PADM/DPS/DKS はユーザ分解が前提で、自動検出がない。自前で使うには、連結行 (または連結変数) を除いた連結成分による検出 (§3-2) と、同型ブロックの検出 (§3-3) が必要になる。
5. 汎用の FJ / Local-MIP 系は LP 不要で、多くの構造型 (SC, SPP, 割当, min-max) で第一候補になる。構造に合わせた移動を加えると強くなる余地がある。

---

## 6. 参照した一次資料

- HiGHS ソース: `/home/user/highs_src/HiGHS/highs/mip/HighsPrimalHeuristics.cpp`, `HighsMipSolverData.cpp`, `HighsMipSolverData.h`, `HighsFeasibilityJump.cpp`, `HighsImplications.h`, `HighsCliqueTable.h`, `../lp_data/HighsOptions.h`
- SCIP ソース (github.com/scipopt/scip, master, 2026-12 時点): `src/scip/heur_{padm,dps,dks,gins,clique,vbounds,locks,shiftandpropagate,feasjump,trivial,indicator,indicatordiving,twoopt,oneopt,trivialnegation,ofins,dualval,zirounding,proximity,multistart,feaspump,conflictdiving,alns,scheduler,lpface,trustregion,undercover,octane,repair}.c`, `src/scip/type_dcmp.h`, `src/scip/scip_dcmp.h`
- GCG ソース (github.com/scipopt/gcg): `src/gcg/heur_{restmaster,xpcrossover,xprins,setcover,greedycolsel,relaxcolsel,ipcolgen}.c`
- MIPLIB 2017 statistics ページ: https://miplib.zib.de/statistics.html
- SCIP Optimization Suite 10.0 報告: https://arxiv.org/abs/2511.18580 (DKS の記述)
- Halbig, Göß, Weninger (2023): https://optimization-online.org/2023/06/exploiting-user-supplied-decompositions-inside-heuristics/
- Gurobi Reference Manual: Partition (https://gurobi.com/documentation/11.0/refman/partition.html), PartitionPlace (https://gurobi.com/documentation/11.0/refman/partitionplace.html), NoRelHeurTime (https://gurobi.com/documentation/current/refman/norelheurtime.html); Gurobi support 記事 "How do I use the No Relaxation (NoRel) heuristic" (https://support.gurobi.com/hc/en-us/articles/30992739009553)
- Local-MIP: https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2024.19
- Khaniyev et al. (2018): https://doi.org/10.1287/ijoc.2017.0797
- そのほかの論文は本文中に書誌を記載した (年・誌名は記憶に基づくものを含む。*(要確認)* 印のものは特に確認が必要)。
