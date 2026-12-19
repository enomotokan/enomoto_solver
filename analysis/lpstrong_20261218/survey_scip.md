# SCIP 10.0.0 の前処理: LP 緩和の下界を上げる手法の一覧

対象ソース: `/tmp/claude-0/s/067691918300/scratchpad/src/scip/src/scip/` (読んだだけ。ビルドしていない)。
行番号は上のディレクトリのファイルの行。

## 凡例

- **[確]** = ソースで確かめたこと (ファイル:行 を添える)。**[推]** = 推測 (ソースの外の知識や、読み込みが浅いもの)。
- 「LP を締めるか」:
  - **締める** = 前処理の後の LP 緩和の実行可能領域が小さくなり、LP 値が上がりうる (整数性を使う丸め、係数の縮小、凸包に近い式への置き換え、整数解だけを残す固定)。
  - **締めない** = 行・列を減らす、LP で同値な変形 (射影・線形結合)、LP にも成り立つ双対の議論。LP 値は変わらない (ただし後の係数強化・カットを可能にする間接効果はありうる)。
  - **場合による** = 固定・限界の締めが整数性を使っているかどうか、などで変わる。
- presolver の doc の行番号はファイル冒頭のコメントの範囲 (おおよそ)。
- 「既定」: `PRESOL_MAXROUNDS` が 0 なら既定では動かない (SCIP の約束: -1 = 無制限、0 = 使わない)。
- 一般原則 [推]: 実行可能領域から点を消す変形 (固定、限界の締め) は LP 値を下げない。LP の行から導ける限界 (活動量による伝播) は LP の中で既に成り立つので、それだけでは LP 値は変わらない。LP 値が上がるのは **整数性を使った丸め** が入ったときだけ。

## 既定の presolver 一覧 (確認した既定値)

| presolver | 既定 maxrounds | timing | 確認行 |
|---|---|---|---|
| milp (PaPILO) | -1 (有効、ただし PaPILO 付きでビルドしたときだけ) | MEDIUM | presol_milp.cpp:116, scipdefplugins.c:113-115 |
| trivial | -1 | FAST | presol_trivial.c:47 |
| boundshift | **0 (無効)** | FAST | presol_boundshift.c:55 |
| inttobinary | -1 | FAST | presol_inttobinary.c:51 |
| convertinttobin | **0 (無効)** | FAST | presol_convertinttobin.c:58 |
| gateextraction | -1 | EXHAUSTIVE | presol_gateextraction.c:57 |
| implics | -1 | MEDIUM | presol_implics.c:49 |
| implint | **0 (無効)** (CHANGELOG:43 にも「既定では無効」とある) | EXHAUSTIVE | presol_implint.c:77 |
| qpkktref | **0 (無効)** | MEDIUM | presol_qpkktref.c:117 |
| dualcomp | -1 | EXHAUSTIVE | presol_dualcomp.c:67 |
| stuffing | **0 (無効)** (cons_linear の singletonstuffing が代わりに有効) | EXHAUSTIVE | presol_stuffing.c:60, cons_linear.c:144 |
| domcol | -1 | EXHAUSTIVE | presol_domcol.c:73 |
| dualagg | **0 (無効)** | EXHAUSTIVE | presol_dualagg.c:68 |
| dualinfer | **0 (無効)** | EXHAUSTIVE | presol_dualinfer.c:73 |
| tworowbnd | **0 (無効)** | EXHAUSTIVE | presol_tworowbnd.c:76 |
| redvub | **0 (無効)** | EXHAUSTIVE | presol_redvub.c:63 |
| sparsify | -1 | EXHAUSTIVE | presol_sparsify.c:66 |
| dualsparsify | -1 | EXHAUSTIVE | presol_dualsparsify.c:84 |
| prop probing (presol 部分) | -1 (ただし maxruns=1) | EXHAUSTIVE | prop_probing.c:68-69, 84 |
| prop vbounds (presol 部分) | -1 | MEDIUM\|EXHAUSTIVE | prop_vbounds.c:119-120 |
| prop symmetry (presol 部分) | -1 | EXHAUSTIVE | prop_symmetry.c:149-150 |
| cons_components (presol 部分) | -1 | FINAL | cons_components.c:77-80 |

注: `presol_components.c` は SCIP 10 にはなく、`cons_components.c` が担う [確] (ファイルの有無を ls で確認)。`presol_implics.c` と `presol_dualagg.c` も指示の一覧にはないが存在するため含めた。

## 主表

| 族 | SCIP の場所 | 何をするか | LP を締めるか | 既定 | 閾値 |
|---|---|---|---|---|---|
| 係数の強化 (片側・両側・大 M) | cons_linear.c `consdataTightenCoefs` (doc 8969-9001, 本体 9003-) | 非連続変数 xi について、bound から 1 動くだけで lhs/rhs が冗長になるなら ai を `max(lhs-minact, maxact-rhs, 0)` に下げ、辺もずらす (9073 の判定、9105 の `MAX3`)。両側の行にも適用 (doc (i)(ii))。寄与しない変数は行から落とす | **締める** [確: doc 8976・8985「to tighten the LP relaxation」]。大 M の M を活動量の最大値まで下げる | 有効 (consPresolLinear 内で無条件、16429 付近 [確]) | 2 変数の行は打ち消し誤差を避ける別処理 (9087-)。`MAXVALRECOMP`=1e6 / `MINVALRECOMP`=1e-5 で活動量を再計算 (175-176, 16359) [確] |
| 係数の強化 (gcd・端数) | cons_linear.c `simplifyInequalities` (doc 11319-11338, 本体 11339)、片側でない行は `rangedRowSimplify` (11227, 11456) | (1) 実行可能性に効かない部分を除く、(2) 余分な端数を落とす (5.2x1+5.1x2+3x3<=8.3 → 5,5,3<=8)、(3) gcd で割って rhs を切り下げる | **締める** [確]。整数性を使う丸めで Chvátal-Gomory 型の切り | `constraints/linear/simplifyinequalities`=TRUE (142) [確] | `MAXACTVAL`=1e9 を超える活動量では行わない (171, 11729) [確] |
| 辺の丸め・正規化 | cons_linear.c `tightenSides` (8882)、`normalizeCons` (4132-) | 全係数・全変数が整数なら lhs/rhs を整数に丸める。有理係数は公倍数を掛けて整数化し gcd で割る | tightenSides は **締める** (整数性で丸め) [確]。normalizeCons 単独は **締めない** (スケーリング) だが後の丸めを可能にする [推] | 有効 [確] | 分母の上限 `MAXDNOM`=10000 (166)、`MAXSCALEDCOEF`=0 (167) [確] |
| 偶奇による固定・集約 | cons_linear.c `aggregateVariables` (doc 11006-11018) | 等式で奇数係数の 0-1 変数が 1 つなら固定、2 つなら x1+x2=1 / x1-x2=0 に集約 | **締める** (偶奇=整数性を使う) [確] | `constraints/linear/aggregatevariables`=TRUE (141) [確] | なし |
| 範囲行の伝播 | cons_linear.c `rangedRowPropagation` (doc 5695-5713) | 範囲行・等式で、整数部分の取りうる値の剰余から解の数を数え、固定・限界の締め・部分制約の追加を行う | **締める** (剰余=整数性)。追加制約 `rangedrowartcons` も LP に入る [確: 156]、効果の大きさは [推] | `rangedrowpropagation`=TRUE (155), `rangedrowartcons`=TRUE (156) [確] | `rangedrowmaxdepth`=INT_MAX、freq=1 (157-158) |
| 行の活動量による限界の締め | cons_linear.c `tightenBounds` (6977)、`fixVariables` (7776) | 行の最小・最大活動量から変数の限界を締める | **場合による**: 連続変数だけなら LP で既に成り立つので LP 値は不変、整数変数の限界は切り上げ・切り下げで **締める**。締めた限界が次の係数強化を可能にする [推] | 有効 | 1 回の呼び出しで最大 `MAXTIGHTENROUNDS`=10 回 (6973) [確]、`maxeasyactivitydelta`=1e6 (135) |
| 制約どうしの集約 (pairwise aggregation) | cons_linear.c `aggregateConstraints` (doc 12564-12571)、`preprocessConstraintPairs` (13288) | 不等式に等式の倍数を足して変数の数を減らす | **締めない** (等式との線形結合なので LP で同値) [推] | **実質無効**: `maxaggrnormscale`=0.0 (133) のとき `tryaggregation` が偽になる (13435) [確] | 重み BIN=1/INT=4/CONT=8 (10978-10980)、整数の乗数だけを許す (12567) [確] |
| 冗長な行・平行な行 | cons_linear.c `detectRedundantConstraints` (13084)、`preprocessConstraintPairs` (13288) | ハッシュで平行な行をまとめ、辺を合わせる。対で包含を見る | **締めない** (行の削除・辺の合成。合成した辺は元の 2 行の共通部分と同じ) [推] | `presolusehashing`=TRUE、`presolpairwise`=TRUE (124-125) [確] | `nmincomparisons`=200000、`mingainpernmincomp`=1e-6 (126-127, 16613-16616) [確] |
| 多重集約 (行の集約の選び方) | cons_linear.c `convertLongEquality` (doc 9574-9580, 本体 9582-) | 等式 a x + s = b の s を消して不等式に変える。s は 連続 > 暗黙の整数 > 整数 > 0-1 の順に選ぶ (9784-9785)、同じ型なら lock 数が少ないもの、次に定義域が広いもの | **締めない** (射影なので LP で同値) [推]。暗黙の整数の候補もここで見つける (9735) [確] | `aggregatevariables`=TRUE。`multaggrremove`=FALSE (160) [確] | 係数の比 `maxmultaggrquot`=1e3 (162, 9725)、`maxdualmultaggrquot`=1e20 (163)。非ゼロを増やさないよう lock 数の上限 `maxnlocksremove`=3/2/1 (9639-9657) [確] |
| 2 変数等式の集約 | cons_linear.c `convertEquality` (10425-)、`convertBinaryEquality` (9470) | 2 変数の等式を集約で消す | **締めない** (LP で同値) [推] | 有効 | — |
| 双対の議論 (1 行だけで lock されている変数) | cons_linear.c `dualPresolve` (doc 10548-10551)、`fullDualPresolve` (14479-) | lock が 1 つだけの変数を多重集約、全体の双対限界の締め、暗黙の整数への型変更 | **締めない** (LP にも成り立つ双対議論) [推] | `dualpresolving`=TRUE (143) [確] | `maxdualmultaggrquot`=1e20 |
| 単一変数の stuffing | cons_linear.c `presolStuffing` (13890) | 1 行にしか出ない連続変数を、費用の比の順に詰めて固定 | **締めない** [推] | `singletonstuffing`=TRUE、`singlevarstuffing`=FALSE (144-145) [確] | — |
| 目的と平行な行 | cons_linear.c `checkParallelObjective` (doc 10295-10297)、`checkPartialObjective` (10177-) | 目的と平行な行から cutoff 限界や下界を得る。下界は `SCIPupdateLocalLowerbound` で直接入れ (10373, 10395)、その行は LP に入れない (10380-10381) | **LP は緩む (行を外す) が、双対限界は直接上がる** [確] | `detectcutoffbound`/`detectlowerbound`/`detectpartialobjective`=TRUE (147-153) [確] | — |
| クリークの抽出 (linear) | cons_linear.c `extractCliques` (doc 7846-, 8290 などで拡張) | 0-1 の係数の組から (否定) クリークと含意を作り、クリーク表に入れる | **締めない** (クリーク表は LP の行ではない。sepa_clique が後でカットにする) [推] | `extractcliques`=TRUE (164) [確] | `maxeasyactivitydelta`=1e6 |
| upgrade | cons_linear.c `SCIPupgradeConsLinear` (18652)、presol の最後 (16647-) | linear を knapsack/setppc/logicor/varbound などに変える | **締めない** (同じ式) が、knapsack の重みの強化やクリーク処理を可能にする [推] | 有効 (presolve の終わりに一度、16647 の `SCIPisPresolveFinished`) [確] | — |
| knapsack の重みの強化 | cons_knapsack.c `tightenWeights` (doc 10326-10371, 本体 10373) | 規則 (1) wi' := weightsum - capacity (片側で冗長なら下げる)、(2) クリーク分割を使って最小の重み和と組で上げる/下げる、(3) クリークごとの最大重みで下げる、(4)(5) 固定すると冗長・他を 0 にするなら重みを上げる | **締める** [確: doc 10331-10332・10352-10353「to tighten the LP relaxation」] | 有効。規則 (1) FAST (10419)、(2) MEDIUM (10582)、(3) EXHAUSTIVE (10891) [確] | クリーク利用は `MAX_USECLIQUES_SIZE`=1000 項目まで (108, 10585, 10689) [確] |
| knapsack の単純化・双対の重み強化 | cons_knapsack.c `simplifyInequalities` (doc 9389-9409)、`dualWeightsTightening` (doc 8409-8427)、`detectRedundantVars` (8165) | ~x に関する双対の式で重みと容量を下げる、gcd で正規化、全対が容量を超えるなら set packing に、一つ以外入るなら logicor に upgrade (8513, 8758)。大きい係数以外が全部最小被覆なら 219y1+…<=219 → 3y1+…<=3 | **締める** [確: doc の例 8420-8427]。set packing への upgrade は LP では同値かそれ以上 [推] | `simplifyinequalities`=TRUE (123) [確] | — |
| knapsack の分解 (disaggregation) | cons_knapsack.c `deleteRedundantVars` (doc 7901-7910)、使用 8016/8284/10584 | クリーク情報で 2 つの部分に分け、x4+x5<=1 の set packing を作って knapsack から外す | **締める** (別の set packing 行が増える) [推] | `disaggregation`=TRUE (122) [確] | — |
| knapsack のクリーク抽出 | cons_knapsack.c `addCliques` (11284) | 容量を超える組からクリークを作ってクリーク表へ | **締めない** (クリーク表) [推] | 有効 | `cliqueextractfactor`=0.5 (143) [確] |
| knapsack の双対固定 | cons_knapsack.c `dualPresolving` (doc 6737-6739) | 独立な knapsack を厳密に解いて固定 | **締める** (整数最適で固定) [推] | `dualpresolving`=TRUE (136) [確] | — |
| knapsack の持ち上げ (superadditive / sequential / GUB) | cons_knapsack.c `sequentialUpAndDownLifting` (3486)、`sequentialUpAndDownLiftingGUB` (3935)、`superadditiveUpLifting` (4670) | 被覆不等式の持ち上げ | **締める** が、**前処理ではない**: 呼び出しは分離の中だけ (4888, 5118, 5243) [確] | 分離のみ。superadditive は `USESUPADDLIFT`=FALSE (127)、GUB は `usegubs`=FALSE (146) [確] | — |
| setppc のクリーク持ち上げ・まとめ | cons_setppc.c `preprocessCliques` (doc 5029-5031, 本体 5033)、`liftCliqueVariables` (4478)、`checkForOverlapping` (3612) | 同じクリークに入る変数を他のクリーク制約に持ち上げ、包含される制約を消し、変数の固定・集約。`cliqueshrinking` は複数の変数を 1 つにまとめる | **締める** (クリーク制約が大きくなり、凸包に近づく) [推] | **既定では無効**: `cliquelifting`=FALSE (113)、呼び出しはその条件の下 (8549) [確]。`addvariablesascliques`=FALSE (117)、`cliqueshrinking`=TRUE (120) | — |
| setppc の多重集約 | cons_setppc.c `removeDoubleAndSingletonsAndPerformDualpresolve` (doc 5632-5659) | 単一・二重に出る 0-1 変数を x = 1-y-z で消し、等式を不等式にする | **締めない** (射影) [推] | 有効 (8531-8537) [確] | — |
| setppc の冗長検出 | cons_setppc.c `detectRedundantConstraints` (6463)、`removeRedundantConstraints` (6786) | 同じ変数の制約をまとめ、包含で消す | **締めない** [推] (packing と covering を partitioning にまとめるのは gateextraction 側) | `presolpairwise`/`presolusehashing`=TRUE (95, 98) [確] | `NMINCOMPARISONS`=200000 (99) |
| varbound の係数の強化 | cons_varbound.c `tightenCoefs` (doc 3887-3889) | 大域限界から変数上限の係数を締める (linear と同じ処理。直接作った varbound 用) | **締める** (大 M の縮小) [確] | 有効 (5260) [確] | — |
| varbound の結合 | cons_varbound.c `preprocessConstraintPairs` (doc 2496-2536, 本体 2538) | 同じ x,y の 2 本の varbound で、y が 0-1 なら辺と係数を組み合わせて 1 本にする (`newb = newlhs - MAX(lhs1-b1, lhs2-b2)`)。x+b1y と y+b2x から限界も出す | **締める** (0-1 の y で係数を選ぶので、2 本の共通部分より強いことがある) [推: 締まり具合は doc の式からの推論] | `presolpairwise`=TRUE (117) [確] | — |
| varbound の upgrade | cons_varbound.c `upgradeConss` (4454) | set packing などに変える | **締めない** [推] | 有効 | — |
| 冗長な変数上限 | presol_redvub.c (doc 30-41) | 同じ連続変数の 2 本の VUB で一方が他方を含むなら消し、y' := y で集約 (653) | **場合による** (0-1 の集約は双対の議論) [推] | **無効** (maxrounds=0, 63) [確] | — |
| logicor の強化 | cons_logicor.c `removeRedundantConssAndNonzeros` (doc 2963-2978) | 包含の検出と、自己包含の解消 (x1+x2+x3>=1 と x1+x2+~x3+x4>=1 から ~x3 を消す) | **締める** (被覆の式から変数が減る) [確: 例] | `strengthen`=TRUE (97) [確] | — |
| logicor の短縮 | cons_logicor.c `shortenConss` (doc 3223-3225) | 含意とクリークで変数を減らし、固定を導く | **締める** (変数を除くと被覆の式が強くなる) [推] | `implications`=TRUE (103) [確] | — |
| logicor の否定クリーク | cons_logicor.c `removeConstraintsDueToNegCliques` (doc 3426-3428) | 否定クリークで冗長な logicor を消し、対応する set packing を作る | **締める** (短い set packing の方が強い) [推] | `negatedclique`=TRUE (102) [確] | — |
| logicor の双対 | cons_logicor.c `dualPresolving` (doc 603-620) | 独立な部分の固定、2 変数の集約 | **締めない** [推] | `dualpresolving`=TRUE (101) [確] | — |
| プロービング (固定・限界・集約) | prop_probing.c `applyProbing` (343-)、`SCIPanalyzeDeductionsProbing` (doc 1305-1312, 本体 1313) | 0-1 変数を 0 と 1 に固定して伝播。両側で同じなら固定 (1425)、限界の和集合で締め (1484, 1503)、y = 線形式 x なら集約 (1549)、連続変数には VLB/VUB (1581, 1593)、0-1 には含意 (1632) | **締める** (片側が実行不能なら固定=整数性、限界の和集合は LP では出ない限界で連続変数の大 M を締める) [確: 処理内容]。効果の大きさは [推] | 有効: presol maxrounds=-1 (69)、`maxruns`=1 (84) [確] | `maxfixings`=25、`maxuseless`=1000、`maxtotaluseless`=50、`maxsumuseless`=0 (86-92) [確] |
| プロービングによる係数の持ち上げ (Achterberg の liftingForProbing 相当) | **SCIP 本体にはない** | 確かめた範囲では prop_probing に係数変更の呼び出し (SCIPchgCoefLinear など) はなく、結果は固定・限界・集約・VLB/VUB・含意だけ (1425-1632) [確]。src 全体で `liftingForProbing` などの名前も見つからない [確: grep] | — | — | — |
| 含意の presolver | presol_implics.c (exec 74-) | x=0 と x=1 で同じ y への含意があれば y の限界を締めるか y = lb+(ub-lb)x に集約 | **場合による** (片側ずつの含意を合わせるので LP より強いことがある) [推] | 有効 (-1, 49) [確] | — |
| クリーク表の掃除 | implics.c `SCIPcliquetableCleanup` (doc 2911-2916, 本体 2923)、`cliqueCleanup` (2648)、`sortAndMergeClique` (1882) | 固定済み変数を除き、空・単一のクリークと重複を消す。同じ変数が 2 回あれば固定 | **締めない** (クリーク表は LP にない)。2 変数の等式クリークを集約する処理は TODO のまま (2887, 2985) [確] | presolve の終わりに呼ぶ (scip_solve.c 608-624, 1032-1043) [確] | — |
| クリーク表の解析 (vbounds の presol) | prop_vbounds.c `propPresolVbounds` (doc 2765-2771, 本体 2773) | 含意グラフの強連結成分をまとめ、x=1 から x=0 への道があれば固定 | **場合による** (固定は締める、集約は同値) [推] | 有効 [確: 119-120] | 変数あたりクリーク数 `maxcliquesmedium`=50、`maxcliquesexhaustive`=100、`minnewcliques`=0.1 (146-149) [確] |
| クリークの拡張 | sepa_clique.c (`maxzeroextensions`=1000, 73) | 分離でのクリークの拡張 | **締める** が **前処理ではない** (分離器) [確] | 分離のみ (`SEPA_FREQ`=0、根のみ, 64) [確] | — |
| 対称性: SST カット・symresack・orbitope | prop_symmetry.c (`addSSTConss` 5205, 線形制約の生成 4938/4948/5560/6122)、cons_orbitope_pp.c `fixTriangle` (548-) | 対称性群から SST 不等式 x_leader >= x_i、symresack の不等式、packing/partitioning orbitope の右上三角を 0 に固定 | **締める** (対称な LP 最適解を切る) [確: 生成箇所]。効果の大きさは [推] | `misc/usesymmetry`=7 (set.c:332)、`addconsstiming`=2 = 前処理の後 (174)、`conssaddlp`=TRUE (167)、`addsymresacks`=TRUE (168)、`sstaddcuts`=TRUE (192) [確] | `maxgenerators`=1500 (154)、`compressthreshold`=0.5 (160)、`maxnconsssubgroup`=500000 (175) [確] |
| 対称性: 前処理中の orbital fixing | prop_symmetry.c `performpresolving` | 前処理中の orbital fixing | — | **無効** (`DEFAULT_PERFORMPRESOLVING`=0、「disabled parameter」, 183) [確] | — |
| 双対推論 | presol_dualinfer.c (doc 29-41) | 連続列から双対変数の限界を出し、被約費用で固定、y_i>0 なら行を等式にする | **締めない** (LP の双対の議論) [推] | **無効** (73) [確] | 等式化は非ゼロ <= `maxrowsupport`=3 の行だけ (83, 2322)、`maxconsiderednonzeros`=100 など (77-82) [確] |
| 双対補償 | presol_dualcomp.c (doc 30-38) | lock が 1 つの変数を、単一連続変数が補えるなら bound に固定 | **締めない** [推] | 有効 (67) [確] | `componlydisvars`=FALSE (70) |
| 支配列 | presol_domcol.c (doc 31-45) | 変数の組の支配関係とクリークから下限への固定 | **場合による** (クリークを使う固定は MIP 専用の議論) [推] | 有効 (73) [確]、`predbndstr`=FALSE (79) | 比較の組の数 `numminpairs`=1024、`nummaxpairs`=1048576 (76-77) [確] |
| 双対集約 | presol_dualagg.c (doc 30-44) | lock が 1 つの変数を x_i = lb + x_j(ub-lb) に集約 | **場合による** [推] | **無効** (68) [確] | — |
| 2 行の限界 | presol_tworowbnd.c (doc 30-54) | 2 行で小さな LP を解いて限界・冗長を出す | **場合による** (LP 由来の限界は LP 値を変えない。整数変数の丸めだけが効く) [推] | **無効** (76) [確] | `maxconsiderednonzeros`=100、`maxretrievefails`/`maxcombinefails`=1000 など (80-84) [確] |
| sparsify | presol_sparsify.c (doc 30-36) | 等式の倍数を足して非ゼロを消す | **締めない** (等式との線形結合) [推] | 有効 (66) [確] | 埋め込み 0 (72-74)、`preserveintcoefs`=TRUE (71)、`maxconsiderednonzeros`=70 (76) [確] |
| dualsparsify | presol_dualsparsify.c (doc 30-46) | 列の倍数を足して非ゼロを消し、新しい変数 y を入れる | **締めない** (変数の置き換え) [推] | 有効 (84) [確] | 埋め込み 1 (90-92)、`minelimnonzeros`=100 (94) [確] |
| stuffing (単独 presolver) | presol_stuffing.c | 単一連続変数を bound に固定 | **締めない** [推] | **無効** (60) [確] | — |
| gate 抽出 (set partitioning・and) | presol_gateextraction.c (doc 70-96) | logicor と set packing の組から AND 制約を、さらに全組の packing があれば set partitioning x+y+z=1 を作る | set partitioning は **締める** (x+y+z>=1 と 2 個ずつの packing より x+y+z<=1 の方が強い) [推]。AND は cons_and の `aggrlinearization`=FALSE (cons_and.c:108) なので同値と思われる [推] | 有効 (57)、`onlysetpart`=FALSE、`searchequations`=TRUE (63-64) [確] | `sorting`=1 (67) |
| inttobinary | presol_inttobinary.c | 定義域 [a,a+1] の整数変数を 0-1 にする | **締めない** (同じ LP)。クリーク・knapsack の処理を可能にする [推] | 有効 (51) [確] | — |
| convertinttobin | presol_convertinttobin.c | 整数変数を 2 進展開し、必要なら knapsack を足す | **締めない** (射影すると同じ区間) [推] | **無効** (58) [確] | `maxdomainsize`、`onlypoweroftwo`=FALSE (62-65) |
| boundshift | presol_boundshift.c | [a,b] を [0,b-a] にずらす | **締めない** | **無効** (55) [確] | `maxshift` (64) |
| trivial | presol_trivial.c (110-150) | 整数変数の端数のある限界を丸め、等しい限界の変数を固定 | **締める** (整数性で丸め。ただし効くのは限界が端数のときだけ) [確] | 有効 (47) [確] | — |
| QP の KKT 追加 | presol_qpkktref.c (doc 30-75) | 0-1 混合の QP に KKT 条件を冗長な制約として足す (SOS1 で相補性) | **締める** (QP のみ、KKT の線形部分が LP に入る) [推] | **無効** (117) [確] | — |
| 暗黙の整数の検出 | presol_implint.c (網行列の検出) | (転置) 網行列の部分行列から、連続変数が整数とみなせることを見つける | **締めない** (LP は不変。MIR などのカットや分枝の役に立つ) [推] | **無効** (77, CHANGELOG:43) [確]。ほかに cons_linear の `convertLongEquality` (9735)・`fullDualPresolve` でも暗黙の整数化を行う [確] | `columnrowratio`=50、`numericslimit`=1e8 (81-82) [確] |
| 成分の分解 | cons_components.c | 独立な成分を見つけ、小さな成分は前処理中に部分 MIP で解いて固定 (941) | **締める** (成分が整数最適で置き換わる) [確: 固定]。大きさの効果は [推] | 有効 (77-80) [確] | 解くのは整数変数 <= `maxintvars`=200 かつ重み <= `maxcompweight`=200 (84, 88, 1561)、ノード上限 10000 (87)、連続の重み 0.2 (90) [確] |
| PaPILO 連携 | presol_milp.cpp (method の登録 398-465) | SingletonCols, CoefficientStrengthening, ConstraintPropagation, SimpleProbing, ParallelRows, SingletonStuffing, DualFix, FixContinuous, SimplifyInequalities, SimpleSubstitution, ImplIntDetection, DualInfer, Probing, DominatedCols, Substitution (Sparsify と CliqueMerging は既定オフ) | CoefficientStrengthening・SimplifyInequalities・Probing は **締める** [推: PaPILO 側のソースは見ていない]。ただし **制約の書き換えが SCIP に戻るのは、列・行・非ゼロのどれかが `modifyconsfac`=0.8 倍以下に減ったときだけ** (1192-1198)。それ以外は固定・限界・集約だけが戻る [確] | 有効 (116) だが純粋な MIP のときだけ (1668-1669) [確] | `modifyconsfac`=0.8 (126)、`abortfac`=0.0008 (121-123)、`hugebound`=1e8 (131)、`maxfillinpersubst`=3、`markowitztolerance`=0.01 (145-146)、`maxbadgesizeseq`=15000 (143)、`enablesparsify`=FALSE (139)、`enablecliquemerge`=FALSE (140)、クリーク併合の `maxcliquesize`=100 (150) [確] |

## 族ごとのまとめ (要点)

### 係数の強化
- 中心は `cons_linear.c: consdataTightenCoefs` (8969-)。knapsack に upgrade された行では `cons_knapsack.c: tightenWeights` (10326-) と `simplifyInequalities`/`dualWeightsTightening` (9389-, 8409-) が担う。どちらも doc に「LP 緩和を締める」と書いてある [確]。
- 両側の行 (範囲行) では `rangedRowSimplify` を呼ぶ (11456) [確]。
- 制約どうしの集約 (`aggregateConstraints`) は `maxaggrnormscale`=0.0 のため既定では動かない (13435) [確]。
- 被覆不等式の持ち上げ (sequential/superadditive/GUB) は分離の中だけで、前処理ではない [確]。

### プロービング
- `prop_probing` は固定・限界・集約・VLB/VUB・含意を作る。制約の係数は変えない [確]。Achterberg の「プロービングによる係数の持ち上げ」に当たる処理は SCIP 本体にはない [確: grep で見つからない]。PaPILO の Probing がこれをするかは見ていない [推]。
- 1 回の実行で `maxruns`=1、固定 25 個で一旦切る [確]。

### クリーク
- クリーク表 (implics.c) は LP の行ではないので、掃除や抽出そのものは LP を締めない。LP に効くのは sepa_clique (分離)、knapsack の重み強化 (クリーク分割を使う)、setppc のクリーク持ち上げ (既定オフ) を通してだけ [確/推]。
- setppc の `preprocessCliques` (持ち上げ・まとめ・包含) は `cliquelifting`=FALSE で既定では無効 [確]。

### 双対の議論
- dualinfer・dualagg・tworowbnd・redvub・stuffing は既定で無効。dualcomp・domcol・cons_linear の dualPresolve は有効 [確]。いずれも LP の値を直接は上げない (LP にも成り立つ議論) と考える [推]。

### 暗黙の整数
- 新しい implint presolver は既定では無効 [確]。cons_linear の多重集約と全体の双対前処理が暗黙の整数を作る [確]。LP 値は変わらない [推]。

### 再定式化
- LP を締めるもの: gateextraction の set partitioning 抽出、cons_components の小成分の求解、対称性の制約、qpkktref (QP のみ・無効) [推/確]。
- 同値なだけのもの: boundshift、convertinttobin、inttobinary、sparsify、dualsparsify、多重集約 [推]。
