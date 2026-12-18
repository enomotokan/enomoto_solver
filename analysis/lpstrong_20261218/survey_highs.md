# HiGHS 1.16.1: MIP の LP 緩和の下界を強くする前処理の一覧

調べたソース: `/tmp/claude-0/s/067691918300/scratchpad/src/highs` (読むだけ。ビルドしていない)。
行番号は 1.16.1 のソースで確かめた位置 (`ファイル:行`)。パスは `highs/` からの相対。
「確認」はソースを読んで確かめたこと、「推測」は理論からの見込みでソースでは確かめていないこと。

## 0. 用語

- **締める**: 前処理の後の LP 緩和の最適値 (最小化なので下界) が上がりうる。つまり LP の実行可能領域が狭くなる (整数性を使った変形、または最適性に基づく固定)。
- **締めない**: LP の値は変わらない (LP として等価な変形。行・列を減らすだけ)。
- **場合による**: 整数の境界の丸めなど、副作用でだけ締まる。
- 既定: MIP では `presolve_mode = 0 (default)` で `usePdlp` でないので、すべての規則が許される (`presolve/HPresolve.cpp:460-467`、`setRulesForFullMode` 380-383)。双対・基底の postsolve のための規則の無効化は `mipsolver == nullptr` (LP) のときだけ (`HPresolve.cpp:509-537`)。

## 1. presolve_rule_off のビットと規則の対応表 (確認: `lp_data/HConst.h:290-320`、名前は `lp_data/HighsModelUtils.cpp:1518-1566`)

| 番号 | ビット値 (1<<番号) | enum | 表示名 | MIP で使われる場所 |
|---|---|---|---|---|
| 0 | 1 | kPresolveRuleEmptyRow | Empty row | rowPresolve (初回スイープでだけ無効化できる) |
| 1 | 2 | kPresolveRuleSingletonRow | Singleton row | singletonRow (同上) |
| 2 | 4 | kPresolveRuleRedundantRow | Redundant row | checkRowRedundant (同上) |
| 3 | 8 | kPresolveRuleEmptyCol | Empty column | emptyCol (同上) |
| 4 | 16 | kPresolveRuleFixedCol | Fixed column | removeFixedCol (同上) |
| 5 | 32 | kPresolveRuleDominatedCol | Dominated column | colPresolve→detectDominatedCol (1 列だけの判定)。**2 列の dominatedColumns はこのビットを見ない** |
| 6 | 64 | kPresolveRuleForcingRow | Forcing row | rowPresolve の checkForcingRow |
| 7 | 128 | kPresolveRuleForcingCol | Forcing column | detectDominatedCol の中 |
| 8 | 256 | kPresolveRuleFreeColSubstitution | Free column substitution | singletonCol (暗黙自由の列の単独列の置換) |
| 9 | 512 | kPresolveRuleDoubletonEquation | Doubleton equation | doubletonEq |
| 10 | 1024 | kPresolveRuleDependentEquations | Dependent equations | removeDependentEquations (**MIP では呼ばれない**、下記) |
| 11 | 2048 | kPresolveRuleDependentFreeCols | Dependent free columns | removeDependentFreeCols (中身はコメントアウト) |
| 12 | 4096 | kPresolveRuleAggregator | Aggregator | aggregator |
| 13 | 8192 | kPresolveRuleParallelRowsAndCols | Parallel rows and columns | detectParallelRowsAndCols |
| 14 | 16384 | kPresolveRuleSparsify | Sparsify | sparsify |
| 15 | 32768 | kPresolveRuleProbing | Probing | runProbing (+ 準備の normaliseCliqueRows、後始末の clique merging・VB 集約) |
| 16 | 65536 | kPresolveRuleEnumeration | Enumeration | enumerateSolutions |
| 17 | 131072 | kPresolveRuleDualFixing | Dual fixing | dualFixing |
| 18 | 262144 | kPresolveRuleZeroCostSingleton | Zero cost singleton | zeroCostSingleton |
| 19 | 524288 | kPresolveRuleColStuffing | Column stuffing | singletonColStuffing |
| 20 | 1048576 | kPresolveRuleDualFixProbing | Dual-fixing probing | runProbing の中の双対固定つき probing (sub-MIP では無効、`HPresolveProbing.cpp:163-164`) |
| 21 | 2097152 | kPresolveRuleInitialSweep | Initial sweep | LP だけ (`mipsolver == nullptr` のとき、`HPresolve.cpp:4110-4112`) |
| 22 | 4194304 | kPresolveRuleFourierMotzkin | Fourier-Motzkin | fourierMotzkin (MIP だけ、1 回) |
| 23 | 8388608 | kPresolveRuleWeaklyDominatedCol | Weakly dominated column | detectDominatedCol の中。5 が off なら 23 も off (`HPresolve.cpp:542-543`) |

**規則の番号を持たない (presolve_rule_off で止められない) MIP の前処理** (確認):
strengthenInequalities (`HPresolve.cpp:4281-4289`、`mipsolver != nullptr` だけで呼ぶ)、rowPresolve の中の整数行の処理一式 (係数の強化・CG 強化・整数化スケーリング・gcd 置換・単一等式の probing・Suhl–Szymanski の 2 値の判定、`HPresolve.cpp:2686-2735, 2806-3490`)、implied integer の検出 (`HPresolve.cpp:3697-3699, 4312`)、2 列の dominatedColumns (`HPresolve.cpp:4295-4301, 4352-4358`)、applyConflictGraphSubstitutions (`HPresolve.cpp:4215-4220`)、extractVarBounds (`HPresolve.cpp:3585`)、scaleMIP (`HPresolve.cpp:4063`)。

## 2. presolve の主ループの順序 (確認: `presolve/HPresolve.cpp:4036-4371`)

1. `checkOriginalModelBounds` で整数変数の境界を丸める (3953-3978)。
2. `initialRowAndColPresolve` (全行の rowPresolve → 全列の colPresolve)。
3. 主ループ: fastPresolveLoop (行単独・変更行・2 項等式・列単独・変更列、縮小が 1% を超える間くり返す、4011-4034) → applyConflictGraphSubstitutions (MIP) → Fourier–Motzkin (MIP、1 回) → aggregator → (縮小 > 5% なら先頭へ) → sparsify (1 回、probing の後で再度許可) → parallel rows/cols (最大 5 回) → fast loop → **strengthenInequalities (MIP)** → fast loop → 初回だけ **dominatedColumns** → **enumerateSolutions** → **detectImpliedIntegers + runProbing** → (LP だけ) dependent equations → clique が増えていれば dominatedColumns をもう一度。
4. 終わりに scaleMIP。
- `bool dependentEquationsCalled = mipsolver != nullptr;` (4189) のため、**MIP では removeDependentEquations は一度も呼ばれない** (確認)。

## 3. 手法の一覧表

列「LP」: ◎ = 締める (主目的)、○ = 締める (副作用・限られた場合)、△ = 場合による、× = 締めない (LP として等価か、縮小だけ)。

| 族 | HiGHS の場所・規則番号 | 何をするか | LP を締めるか | 既定 | 閾値 (決め打ち) |
|---|---|---|---|---|---|
| **係数の強化 (大 M、1 行)** | `HPresolve::rowPresolve` の `strengthenCoefs` (`HPresolve.cpp:3426-3489`)。規則番号なし | 片側の行 (≤ または ≥) で、整数変数の係数 \|a_j\| が「最大活動量 − 右辺」(=d) を超えるとき、係数を d に下げて右辺も同じだけ動かす (Savelsbergh の係数の強化、大 M の M を縮める)。連続変数は飛ばす | ◎ 締める。整数変数が境界にあるとき同じ点を切る一方、分数解を切る (ビッグ M の弱い緩和を直す) | 入る (MIP、整数を含む片側の行すべて) | `primal_feastol` を超えたときだけ (3445, 3452)。含意行境界が有限であること (3468-3470, 3480-3482) |
| **係数の強化 (cover による反復、strengthenInequalities)** | `HPresolveStrengthenIneq.cpp:14-273`。呼び出し `HPresolve.cpp:4281-4289`。規則番号なし | 各行を「ax − ub ≤ 0」に直し、最大違反量 (maxviolation) を cover を使って少しずつ配り直し、残った「削減コスト」で整数変数の係数を (reducedcost − maxviolation) だけ下げる。上の 1 行の係数の強化より強い (複数変数を同時に見る、MIR 寄りの丸め) | ◎ 締める | 入る (MIP の主ループで毎回) | 行の長さ ≤ max(1000, 列数/20) (34-36)。範囲行・2 本未満は飛ばす (30-31)。変数の上限−下限 ≤ 1000 (170)、smallVal = max(100·feastol, feastol·maxviolation) (146-148)、1e-3 (181)。全変数の境界が有限でないと飛ばす (85-88) |
| **CG 強化 (Chvátal–Gomory、行の丸め)** | `rowPresolve` 内 (`HPresolve.cpp:3264-3415`)。Achterberg ら 2020 §3.4。規則番号なし | 全整数の片側の行で、変数を下限 0 に平行移動・補変数化し、スケール s を試して係数と右辺を切り上げる。どの係数も弱くならず、少なくとも 1 つが強くなるときだけ行を置き換える | ◎ 締める (正しい CG カットで行そのものを置き換える) | 入る (整数スケールが見つからない全整数の非範囲行) | `maxDynamism = 1e5` (3270)。スケール候補 t/max\|a\|, t/min\|a\|, (2t−1)/(2 min\|a\|)、t = 1..5 (3359-3364) |
| **整数化スケーリング + 右辺の丸め** | `rowPresolve` 内 (`HPresolve.cpp:3083-3262`)。規則番号なし | 全整数の不等式で係数を整数にするスケールを探し、右辺・左辺を丸める (例: 2x+2y ≤ 3 → x+y ≤ 1)。スケールが大きいときは辺だけ締めるか、元より強いときだけ戻す | ◎ 締める (右辺の丸めは CG の特殊な場合) | 入る | `maxVal > 1000 && intScale > 100` なら整数値には直さない (3210)。intScale は `integralScale` で求める |
| **等式の gcd による置換 / 連続→暗黙整数** | `rowPresolve` 内 (`HPresolve.cpp:2933-3080`)。規則番号なし | 全整数 (または連続 1 本以外整数) の等式で、gcd を使い x1 = d·z + b と置換して整数の格子に合わせる。連続変数 1 本のときはスケールして暗黙整数に変える | ○ 締める (整数の格子に合わせた後の境界丸めで LP が締まる。置換そのものは LP 等価に近い) | 入る | `intScale <= 1e3` (2958, 2980) |
| **単一等式の簡単な probing** | `rowPresolve` 内 (`HPresolve.cpp:2806-2931`)。Achterberg ら 2020 §3.6。規則番号なし | 活動量の上限と下限の中点が右辺に等しい等式で、係数が (上限−右辺) に等しい 2 値変数があれば、他の全変数をその 2 値変数の 1 次式で置換する | ○ 締める (他の変数が 2 値に結びつくので、緩和でも端点に縛られる) | 入る | `small_matrix_value` での一致判定 (2814-2816, 2822-2827) |
| **2 値変数の 1 本の判定 (Suhl–Szymanski)** | `rowPresolve` 内 (`HPresolve.cpp:2686-2735`)。規則番号なし | 2 値変数を逆の境界にすると行が実行不可能になるなら、その 2 値変数を固定する | ○ 締める (固定) | 入る | なし (feastol だけ) |
| **境界の整数丸め** | `checkOriginalModelBounds` (`HPresolve.cpp:3953-3978`)、`changeColUpper/Lower` の丸め (1521-1525 ほか)、含意境界を整数列には列境界として置く (`HPresolve.cpp:790-823`) | 整数変数の境界を ceil/floor する。行から出た含意境界も整数列なら実際の境界にする | ○ 締める (分数の境界が丸められる分だけ) | 入る | 含意境界の採用幅 `1000·primal_feastol` (774) |
| **プロービング (固定・含意・置き換え)** | `HPresolve::runProbing` (`HPresolveProbing.cpp:28-304`)、1 変数の処理は `HighsImplications::runProbing` (`mip/HighsImplications.cpp:357-495`)、`computeImplications` (15-214)。規則 15 | 2 値変数を 0 と 1 に仮に固定して伝播する。(a) 片方が不可能なら固定、(b) 両方で同じ境界が出れば境界を締める (lb = min, ub = max、466-484)、(c) 両方で別の値に固定される変数は 2 値の 1 次式で置換 (457-466)、(d) 2 値どうしの含意は 2 要素の clique として表に入れ (139-158)、(e) 2 値でない変数への含意は VLB/VUB として記録 (164-191) | ◎ 締める (固定・境界・置換・clique の追加。clique はその後 clique merging で行に入る) | 入る (presolve の主ループ、`HPresolve.cpp:4311-4319`)。さらに root の分離で、LP の分数の 2 値でまだ probing していないものを probing する (`HighsImplications.cpp:790-808`、`HighsSeparation.cpp:96`) | 初期の予算 `probingContingent = 1000` (`HPresolve.cpp:105`)。スコア min(5000, 上の含意数×下の含意数) (`HPresolveProbing.cpp:23`)。打ち切り: 削除数 > max(1000, (m+n)/20) (201-209)、新 clique / 含意 > max(1e6, 2·nnz) (214-219)、近傍問い合わせ予算 max(1e5, 10·nnz) (80-83)。clique 表の上限は presolve 中 `setMaxEntries(nnz)` → 2e6 + 10·nnz (`HPresolveProbingUtil.cpp:201`、`HighsCliqueTable.h:336`)。含意を clique に入れる上限 1e5 + nnz (`HighsImplications.cpp:101`) |
| **双対固定つき probing** | `HighsImplications::runProbing` の `dualFixProbingActive` (`HighsImplications.cpp:363-417`)、`HighsDomain::DualFixProbingPropagation` (`mip/HighsDomain.cpp:646-870`)。規則 20 | probing の枝の中で、冗長になった行のロックを外し、ロックのなくなった変数を双対の理由で固定する。両方の枝で同じなら大域固定、逆なら 2 値の同値・補の clique を加える | ○ 締める (最適性に基づく固定・関係。実行可能領域を狭める) | 入る (sub-MIP では切る、`HPresolveProbing.cpp:163-164`) | probing と同じ |
| **probing による持ち上げ (liftingForProbing)** | `HPresolve::liftingForProbing` (`HPresolveProbing.cpp:306-496`)。Achterberg ら 2020 (論文中 "lifting for probing")。規則 15 の中、オプション `mip_lifting_for_probing` | probing で x_j=0/1 にしたとき冗長になる行を記録し、その冗長量を係数として行に足す (clique をなす 2 値の組で最大の得点のものを選ぶ)。両方の値で冗長なら行を消す | ◎ 締める (行を 2 値変数で持ち上げる = 妥当で強い行に置き換える) | **既定では入らない**: `mip_lifting_for_probing` の既定値は −1 (= 切) (`lp_data/HighsOptions.h:715, 1219-1220`、使用 `HPresolveProbing.cpp:106, 293`)。値 0 で入り (既存の非零だけ変える)、> 0 で fill-in も許す (325) | 連続変数が 2% 以上あること (103-107)。機会は最大 max(1e5, 10·行数) (100-101)。probing が行・列を何も消さなかったときだけ (295)。密な行 (長さ > max(1000, 列数/20)) には足さない (344-346)。fill-in の上限 max(10·表の長さ, nnz/100) (457-458)。得点の重み 0.5 (433) |
| **Enumeration (行の解の列挙)** | `HPresolve::enumerateSolutions` (`HPresolveEnumeration.cpp:16-530`)。規則 16 | 2 値変数だけの短い行について実行可能な 0/1 の組を全部列挙する。全部で高々 1 個が 1 (または高々 1 個が 0) なら clique を加え、2 変数がいつも同じ・逆なら等式 clique (=置換) を加え、2 値でない変数の最悪の境界 (全解での min/max) で境界を締める | ◎ 締める (行単独では LP が気づかない clique・置換・境界を明示する) | 入る (`HPresolve.cpp:4304-4309`) | 行の長さ ≤ 8 (54)、調べる行 ≤ 400 (55)、解 ≤ 2^8 (56)、行の重なり 50% を超える行は捨てる (58)、連続 6 回失敗で止める (60) |
| **クリークの正規化** | `HPresolve::normaliseCliqueRows` (`HPresolveProbingUtil.cpp:16-176`)、probing・enumeration の準備 (`prepareProbing` 188) の初回だけ | 全 2 値の行で、整数スケールしてから係数 > 右辺の変数を固定し、残りの 2 本の最小係数でも右辺を超えるなら、行を x1+…+xn ≤ 1 (補変数込み) の set packing に書き換える | ◎ 締める (例 3x+3y+5z ≤ 5 → x+y+z ≤ 1。元の行より強い) | 入る (規則 15 か 16 が許されていれば) | `maxDynamism = 1e5` (45)、`intScale > 1e3` なら飛ばす (86) |
| **クリークの取り出し** | `HighsCliqueTable::extractCliques` (`mip/HighsCliqueTable.cpp:954-1093, 1455-1600`)、目的関数からの `extractObjCliques` (1601-1683)。prepareProbing (`HPresolveProbingUtil.cpp:226-245`) | 行から clique (2 値の互いに排他な組) と VLB/VUB を取り出して表に入れる。目的関数の上界 (既知解) からも clique を出す | × 表を作るだけ (LP を締めるのは下のまとめ・拡張と clique カット) | 入る | 表の上限 (上記) |
| **クリークのまとめ・拡張 (clique merging / lifting)** | `HighsCliqueTable::runCliqueMerging(HighsDomain&)` (`mip/HighsCliqueTable.cpp:2240-2411`)、適用は `HPresolve::finaliseProbing` (`HPresolveProbingUtil.cpp:263-294`) | 行から来た clique ごとに、全員と衝突する 2 値変数を衝突グラフから集めて clique を極大に広げ、その変数を元の行に係数 ±1 で足す (cliqueextensions、2356, 2379)。広げた clique が他に含まれれば行を消す (deletedrows)。等式 clique に衝突する変数は 0 に固定 (2326-2329) | ◎ 締める (set packing 行を極大 clique に持ち上げる。LP の分数解 0.5,0.5,0.5 型を切る) | 入る (probing・enumeration の後始末で毎回)。root の分離中にも呼ばれる (`HighsImplications.cpp:822-833`) | 新しい項の上限 `numEntries + モデルの非零数` (2247) |
| **クリークによる置き換え (substitution)** | `HighsCliqueTable::processNewEdge` → `recordSubstitution` (`mip/HighsCliqueTable.cpp:654-748`)、`HPresolve::applyConflictGraphSubstitutions` (`HPresolveProbingUtil.cpp:332-424`)、`fixSubstitutedCols` (`HighsCliqueTable.cpp:2074`) | x+y ≤ 1 と (1−x)+(1−y) ≤ 1 が両方あるなど x = 1−y (または x = y) が分かったとき、x を消して y で置換する。probing の置換 (x = a + b·y) も同じ関数で適用 | ○ 締める (置換で 2 変数の関係が LP にも厳密に入る。もとの 2 本の不等式だけなら LP は同値) | 入る (MIP の主ループで毎回、`HPresolve.cpp:4215-4220`) | なし |
| **変数境界 (VLB/VUB) の集約** | `HPresolve::extractVarBounds` (`HPresolveVarBndAggregation.cpp:13-116`、`HPresolve.cpp:3585`)、`HPresolve::aggregateVarBounds` (118-327、`finaliseProbing` 327 から) | 2 値 1 本 + 他の行から y ≥ a·x + b 型の VLB/VUB を取り出し、同じ y の VLB のうち 2 値どうしが clique をなすものを clique cover でまとめて 1 本の y ≥ lb + Σ a_i x_i に書き換え、残りの元の行を消す | ◎ 締める (clique で排他な複数の VLB を 1 本に足し合わせるので、各 VLB より強い) | 入る (probing の後始末) | 標準化した係数が変数の幅を超えるものは使わない (207, 231)。整数列の VLB/VUB は MIR で強化 (`HighsImplications.cpp:516-534`、f0 が 0.005〜0.995 の外なら強化しない 527-530) |
| **implied integer の検出** | `HPresolveImpliedInts.cpp` の `isImpliedInteger`/`convertImpliedInteger`/`detectImpliedIntegers` (83-191)、`isImpliedIntegral` (13-81)。呼び出し `HPresolve.cpp:3697-3699, 4312`。規則番号なし | 連続変数が、全整数・整数係数の等式 (または双対の条件) で整数値しかとれないなら暗黙整数にする。整数に変えるときに境界を含意境界まで締めて丸める (171-190)。`isImpliedIntegral` の双対の判定では行の辺を丸める (54-79) | ○ 締める (境界・行の辺の丸め。また暗黙整数を含む行も上の CG 強化・係数の強化の対象になる、`rowsizeImplInt` 2686, 2806) | 入る | なし |
| **dominated columns (2 列)** | `HPresolve::dominatedColumns` (`HPresolveDominatedCols.cpp:15-584`)。Achterberg ら §6.4、Gamrath ら 2015。**規則番号なし** (bit 5 では止まらない) | x_j が x_k を支配するとき x_j = u_j または x_k = l_k の最適解がある。clique・含意で確かめられれば固定、そうでなければ予測の境界解析 (Gamrath の定理 3) で境界を締める | △ 場合による (最適性に基づく固定・境界。LP の最適値が上がることはあるが主目的ではない) | 入る (初回と、probing で clique が増えた後にもう一度、`HPresolve.cpp:4295-4301, 4352-4358`) | 仕事の上限 max(10·nnz, 1e7) + 1e4×(削減数) (75-87) |
| **dominated column (1 列) / weakly dominated / forcing column** | `HPresolve::detectDominatedCol` (`HPresolve.cpp:3752-3887`)。規則 5・23・7 | 列の双対の範囲から、被約費用の符号が決まる列を境界に固定する。forcing column は列と行を消す | × (LP の最適性の議論なので LP の値は変わらない) | 入る | 双対実行可能性の許容誤差、`dual_feasibility_tolerance / dynamism` (3829-3832) |
| **dual fixing** | `HPresolve::dualFixing` (`HPresolveDualFixing.cpp:13-361`)、`colPresolve` (`HPresolve.cpp:3723-3731`)。規則 17 | ロックのない向きへ変数を固定する。単一等式の拡張 (§6.1) で 2 値と置換、最悪の境界で境界を締める | × LP の最適解も同じ向きへ動かせるので LP の値は同じ (推測ではなく理論上の性質。ソースは固定・置換だけ)。境界の強化分は △ | 入る | 置換する行の長さ ≤ 1000 (36)、大きすぎる境界 (feastol/1e-14 超) は使わない (238-248) |
| **column stuffing (単独列の詰め込み)** | `HPresolve::singletonColStuffing` (`HPresolveColStuffing.cpp:14-257`)。規則 19 | 1 行にだけ出る単独列を費用/係数の比で並べ、ナップサック型の議論で固定する | × (LP の最適解の並び順に沿った固定なので LP の値は変わらない、推測) | 入る | 整数列が入るときは重みが全部等しいことを要求 (158-165) |
| **zero cost singleton** | `HPresolve::zeroCostSingleton` (`HPresolveZeroCostSingleton.cpp:12-74`)。規則 18 | 費用 0 の連続単独列を範囲行から外して行を緩める | × (緩和。LP は等価) | 入る | なし |
| **forcing rows** | `rowPresolve` の `checkForcingRow` (`HPresolve.cpp:3495-3580`)。規則 6 | 行の活動量の上限 (下限) が行の下限 (上限) に等しいとき、全変数をその境界に固定して行を消す | × (LP でも強制されるので等価) | 入る | `primal_feastol / dynamism` (3507-3510) |
| **implied equation** | `rowPresolve` (`HPresolve.cpp:2764-2780`) | 双対の議論で不等式の片側を等式にする | × | 入る | なし |
| **doubleton equations** | `HPresolve::doubletonEq` (`HPresolve.cpp:2269-2428`)。規則 9 | 2 変数の等式で片方を消す。両方整数なら整数性の条件を確かめ、残る変数の境界を丸める | △ 整数どうしのときの境界の丸めで少し締まる。他は等価 | 入る | なし |
| **aggregator (暗黙自由列の置換)** | `HPresolve::aggregator` (`HPresolveAggregator.cpp:14-132`)。規則 12 | 暗黙自由な列を等式で置換して消す。整数列は暗黙整数性が確かめられたときだけ | × (暗黙自由なので LP は等価) | 入る | `presolve_pivot_threshold = 0.01`、`presolve_substitution_maxfillin = 10` (`HighsOptions.h:1717-1720, 1764-1766`)、連続 3 回の fill-in 超えで止める (112) |
| **sparsify** | `HPresolve::sparsify` (`HPresolveSparsify.cpp:13-259`)。規則 14 | 等式の倍数を他の行に足して非零を減らす | × (行の線形結合なので LP は等価) | 入る (MIP では基底の postsolve が要らないので許される、`HPresolve.cpp:4184`) | スケール \|s\| > 1e3 は使わない (95, 179)。連続だけの行で整数を含む行を消すときは fill-in を許さない (65-67) |
| **parallel rows / cols** | `HPresolve::detectParallelRowsAndCols` (`HPresolveParallelRowsAndCols.cpp:15-727`)、`equalityRowAddition` (729-)。規則 13 | 平行な行は強い方の辺を残して 1 本にする。ほぼ平行 (単独列だけ違う) なら等式を足す。平行な列は支配なら固定、そうでなければ 1 列にまとめる (整数の条件つき) | × (LP は等価。列のまとめは変数の置換) | 入る (最大 5 回、`HPresolve.cpp:4255-4256`) | 整数列のまとめでスケールの上限 (303, 318) |
| **dependent equations** | `HPresolve::removeDependentEquations` (`HPresolveDependent.cpp:12-183`)。規則 10 | 等式の階数落ちを LU で見つけて消す | × | **MIP では呼ばれない** (`HPresolve.cpp:4189`) | 時間 min(1%·time_limit, 100 秒) (91-93) |
| **Fourier–Motzkin** | `HPresolve::fourierMotzkin` (`HPresolveFourierMotzkin.cpp:14-863`)。規則 22 | 連続変数を Fourier–Motzkin で射影して消す (目的は z の行にして消すこともある) | × (連続変数の射影は LP の値を保つ) | 入る (MIP、1 回、`HPresolve.cpp:4222-4227`) | 係数 ≤ 1e3 (25)、失敗 100 回 (28)、ヒープ 1e4 (30) |
| **単独行・単独列・空行・空列・固定列** | `singletonRow`、`singletonCol`、`emptyRow`、`emptyCol`、`removeFixedCol`。規則 0-4, 8 | 基本の縮小 | × (整数列の境界丸めだけ ○) | 入る | なし |
| **scaleMIP** | `HPresolve::scaleMIP` (`HPresolve.cpp:1885-1930`)、`presolveReturn` 4063 | 行・列のスケーリング | × | 入る | — |
| **reduced cost fixing** | `HighsRedcostFixing::propagateRootRedcost` / `addRootRedcost` / `propagateRedCost` (`mip/HighsRedcostFixing.cpp:37, 74, 195`)。presolve の外 | root の LP の被約費用と上界 (既知解) から変数の境界を締める。root の被約費用は lurking bound として保存して上界が良くなるたびに使う | ○ 締める (境界。既知解が必要。restart の前処理にも引き継がれる) | 入る (既知解があるとき) | 大きい定義域の段数 2^k、k = max(5, min(10, round(log(\|D\|/10)))) (207-210) |
| **symmetry: orbital fixing / orbitope** | `HighsSymmetryDetection::run`、`StabilizerOrbits::orbitalFixing` (`presolve/HighsSymmetry.cpp:272`)、`HighsOrbitopeMatrix::orbitalFixing` (651)。root の LP 評価で `globalOrbits->orbitalFixing` (`mip/HighsMipSolverData.cpp:2090`) | 対称性を検出し、軌道に沿って変数を固定する。対称性を壊す不等式は**行として加えない** (HighsSymmetry.cpp に addCut/addRow なし、確認) | △ (固定は最適性に基づくので LP が締まることがある。行の追加はしない) | 入る (`mip_detect_symmetry = true`、`HighsOptions.h:1159-1160`) | — |
| **MIP restart の前処理** | `HighsMipSolverData::performRestart` (`mip/HighsMipSolverData.cpp:1528-1660`)、判定 2341-2356, 2702-2727 | root で整数列の一定割合が固定されたら、LP のカットを行としてモデルに付け (1544-1545 `appendCutsToModel`)、締まった大域境界で presolve をやり直し、カットはプールに戻す (`HPresolve.cpp:4752` `moveCutsToPool`)。clique 表・含意は引き継ぐ | ◎ 締める (固定・境界で係数の強化・probing・clique merging がもう一度効く。カットも保たれる) | 入る (`mip_allow_restart = true`、`HighsOptions.h:1163-1165`) | 最初の root LP の後: 不活性な整数列 ≥ 10% (2343-2344)。分離の後: ≥ 2.5% (sub-MIP は 10%) か、初回で > 0% (2709-2711) |
| (参考) カット・双対証明の係数の強化 | `HighsDomain::tightenCoefficients` (`mip/HighsDomain.cpp:2918-2960`)。呼び出し `HighsCutGeneration.cpp:1189, 1284, 1341`、`HighsLpRelaxation.cpp:830, 922, 1043` | 上の strengthenCoefs と同じ係数の強化を、カットと双対証明に施す (モデルの行には使わない) | ◎ (カットについて) | 入る | `feastol` |
| (参考) 含意境界カット | `HighsImplications::separateImpliedBounds` (`mip/HighsImplications.cpp:780-`) | probing で得た VLB/VUB・含意から違反する 2 変数のカットを作る | ◎ (カット。前処理ではない) | 入る | — |

## 4. ソースで確かめた注意点

1. **lifting for probing は既定で切** (`mip_lifting_for_probing` 既定 −1、`HighsOptions.h:715, 1219-1220`)。入れるには 0 (fill-in なし) か正の値 (fill-in あり) にする。しかも連続変数が 2% 未満のモデルでは機会を集めない (`HPresolveProbing.cpp:103-107`) ので、純 0-1 の問題では入れても働かない。さらに probing がその回に行・列を消した場合は実行しない (295)。
2. **2 列の dominatedColumns は presolve_rule_off のビット 5 で止まらない** (`HPresolve.cpp:4295-4301` に `allow_rule_` の判定なし、`HPresolveDominatedCols.cpp` にも `allow_rule` の参照なし)。
3. **MIP では dependent equations を呼ばない** (`HPresolve.cpp:4189`)。
4. **strengthenInequalities・CG 強化・係数の強化・implied integer は規則番号を持たず、止める手段がない** (MIP なら必ず走る)。
5. normaliseCliqueRows・clique merging・VLB 集約は runProbing/enumerateSolutions の prepare/finalise の中にあるので、ビット 15 と 16 を両方切ると走らない (`HPresolveProbing.cpp:37, 278`、`HPresolveEnumeration.cpp:26` と後始末)。
6. normaliseCliqueRows は初回 (clique を取り出す前) だけ (`HPresolveProbingUtil.cpp:184-188`)。その後に伝播で set packing になった行は正規化されない (コード中の todo、186-187)。
7. Initial sweep (ビット 21) は LP だけ (`HPresolve.cpp:4110-4112`)。

## 5. 推測 (ソースでは確かめていないこと)

- LP の下界への効果の大きさは問題に強く依存する。以下は理論と一般的な経験からの見込み:
  - 大 M を含むモデル (固定費・施設配置・スケジューリングの選言) では、strengthenCoefs と strengthenInequalities が最も効くと見込む。
  - set packing・割り当て型の 0-1 モデルでは、normaliseCliqueRows + probing で得た 2 要素 clique → clique merging の組み合わせが効くと見込む。
  - 連続変数を 2 値でオン・オフするモデル (y ≤ U·x 型が複数あり、x どうしが排他) では VLB 集約と lifting for probing が効くと見込む。
- dual fixing・column stuffing・dominated column は MIP の最適値を保つ議論で、LP の最適値は (境界を締める副作用を除いて) 上げないと見込む。
- restart の効果は、root で固定が進んだ後の係数の強化 (境界が締まるので最大活動量が下がり、大 M がさらに縮む) によるものが大きいと見込む。
