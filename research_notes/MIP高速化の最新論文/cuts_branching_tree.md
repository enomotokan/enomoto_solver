# カット・分枝・木探索・restart・木の大きさの推定の最近の論文 (2023〜2026)

- 調べた日: 2026-12-11。ENOMOTO の既存の調べ (analysis/cutsurvey_20261204、analysis/survey_20261202、analysis/mip_survey_20261011.md、analysis/parpapers_20261204、analysis/lcgbb_lit_20261211、analysis/cutsel_ens_20261110.md ほか) を `grep -rlE --include='*.md'` で第一著者名・arXiv 番号・題名の語で突き合わせ、既に出ているものは本文から外して末尾 (問 3 の「既出」) にまとめた。
- 原文の確かめ方: arXiv API で要旨を取得し、Patel・Hojny–Roy・Bonami ほかの 3 本は PDF を文字にして表まで読んだ。Bayramoğlu ほかは arXiv HTML から表を読んだ。ほかは要旨だけ。ZIB・Semantic Scholar のサイトはこのセッションの網から引けなかった (www.zib.de、www.semanticscholar.org が名前解決できない)。
- 見込みの印: ◎ すぐ試す価値が高い / ○ 試す価値あり / △ 条件付き・効果の根拠が弱い / ✕ ENOMOTO には向かない。
- 数字はどれも著者の自己申告で、テスト集合・ソルバー・時間制限が論文ごとに違う。

## 問 1: 2023〜2026 年に、新しいカット族・カット選択や管理・カットの強化で MIPLIB 級の集合での効果を報告した論文はどれか (既知の Xu ほか・Dash–Goycoolea・local cuts・(l,S)・Lagromory・Turner ほかの adaptive・Mexi ほかの cut-based conflict は除く)

### Takeaway
汎用ソルバーの水準で計測した証拠があり、ENOMOTO に直接持ち込めそうなのは、Hojny–Roy の「係数の種類が少ない knapsack」の扱い (◎/○) だけだった。木の中での knapsack カットで 4% 前後、難しい問題で 8〜20% 速くなったと報告されている。ほかは特定の構造向け (Bonami ほかの 2 値化したフローの MIR)、ルート限定のギャップ閉鎖の指標だけ (Kazachkov–Balas)、同じ形の問題を繰り返し解く設定向けの学習 (Becu ほか、Guaje ほか)、GPU や NN の学習 (GCS) のどれかで、優先度は下がる。理論の論文 3 本 (Han–Kazachkov、Jiang、Shah–Dey–Molinaro) は、「カットはルートに寄せ、木の中では強いものだけを入れる」という今の方針を支える。

### Cited Findings

**(1) Hojny, Roy, "Computational Aspects of Lifted Cover Inequalities for Knapsacks with Few Different Weights", arXiv:2412.14919 (v2), 2024〜2025 — 見込み ◎〜○**
- 中身: 係数の種類が少ない (σ 種類の) knapsack を "sparse knapsack" と呼ぶ。この場合、構造の同じ極小 cover の同値類は多項式個しかない。そこで、同値類ごとに lifted minimal cover inequality (LCI) を厳密に分離する手順と、sorting network による拡張定式化を示した。— [arXiv:2412.14919](https://arxiv.org/abs/2412.14919)
- MIPLIB 2017 の knapsack の約 41% は係数が 4 種類以下だった。係数が 4 種類の knapsack の 40% は変数が 120 個を超える。— [arXiv:2412.14919](https://arxiv.org/pdf/2412.14919v2)
- 計算結果 (SCIP、σ=3〜4 の knapsack を作る MIPLIB 2017 の 183 問から数値不安定なものを除いた集合、2 時間) — [arXiv:2412.14919](https://arxiv.org/pdf/2412.14919v2)
  - SCIP の既定の knapsack カット: σ=4 の knapsack だけ木の中でも分離し、ほかはルートだけとする設定 (0SR) にした。全体 (88 問) で 135.10 s → 129.78 s (約 −3.9%)、解けた問題は 84 → 86。(6000,7200) の難しい部分集合では 2680.59 → 2161.04 s。
  - そこに厳密な LCI を足す設定 (SSR) では、(1000,7200) で +2.1%、最も難しい部分集合で 7.7% さらに改善した。4 時間制限の (6000,14400) では 5.1% 改善した。
  - LCI だけに置き換える設定 (S0R) は遅くなった。σ=3 まで広げると厳密な LCI は効かなかった。著者の見立ては、SCIP の発見的分離は GUB の情報を使うので強いこと、厳密な LCI は密で LP が重くなることの 2 つ。
  - 著者の結論: sparse な knapsack は木の中での分離が大きく効く。一般の knapsack はルートだけの方がよい。
- 手間: 中程度。行ごとの係数の種類を数えて σ ≤ 4 の行に印を付け、その行だけ木の中で cover/knapsack カットを呼ぶ。この部分は小さい。厳密な LCI の分離 (sorting) は追加の作業になる。
- 当たる弱点: ENOMOTO の lifted cover (HiGHS 移植) は 40 問で 18 → 16 問、SGM +3.0% と悪かった (cutsurvey_20261204、cutmix_20261111)。また木の中のカットは `NODE_CUT_ADAPT` が悪かった。この論文は、行の種類で「木の中で分離する knapsack」を選ぶという、まだ試していない切り口を出している。

**(2) Kazachkov, Balas, "Monoidal strengthening of simple V-polyhedral disjunctive cuts", IPCO 2023 / Math. Program. 210:567–590 (2025), arXiv:2303.00237 — 見込み △**
- 中身: 部分的な分枝木の葉の disjunction (最大 64 項) から、V-多面体の形の LP で disjunctive cut (VPC) を作る。拡張定式化の補助変数の値を LP の解から復元し、整数性を使う monoidal strengthening を適用する。— [arXiv:2303.00237](https://arxiv.org/abs/2303.00237)、[Math. Program. 版](https://link.springer.com/article/10.1007/s10107-024-02185-x)
- 効果: 一部の問題では、強化でカットのギャップ閉鎖が 0% から 100% になった。disjunction が大きいと強化の効きが落ちる。GMIC と強化前の VPC は効く問題が補い合う。— [arXiv:2303.00237](https://arxiv.org/abs/2303.00237)
- 解く時間の改善は要旨には書かれていない。ルートのギャップ閉鎖の指標が中心。コードは [GitHub akazachk/strengthening](https://github.com/akazachk/strengthening) にある。
- 手間: 大きい。部分木を作り、PRLP を解き、強化する必要がある。
- 当たる弱点: cutsurvey_20261204 §3.3 の「離接で上がらない型 (mad・markshare2 など)」と「根で停滞する一般整数 (gen-ip002)」。ただし ENOMOTO の記録では、1 列の離接で上がる幅が A < 0.1% の問題が多い。多項の disjunction で上がるかを安く確かめるまでは優先しない。

**(3) Bonami, Dash, Derkach, Lodi, "Cutting Planes for Binarized Network Flow Problems", arXiv:2511.22838 (v2 2026-04、INFORMS J. Optimization に投稿中) — 見込み △**
- 中身: 上下限のある一般整数のフロー変数を、2 値の補助変数の線形結合に置き換える (full、unary、logarithmic などの 2 値化)。CPLEX の性能は 2 値化の仕方で大きく変わり、full の定式化では split cut が強く効く。その強い split cut は、フロー保存の行に MIR の式を直接当てれば得られる。Marchand–Wolsey 型の集約では見つからない。— [arXiv:2511.22838](https://arxiv.org/abs/2511.22838)、[データ](https://github.com/anton-derkach1/binarizations)
- 実験: FCT・CMST の生成問題。CPLEX 22.1.2 と Gurobi 13.0、3600 s 制限。「フロー保存の行からの formulation cuts を先に入れてから既定で解く」のが良く、CPLEX と Gurobi の両方で再現した。全カットを入れた CPLEX のルートのギャップ (FCT 0.24%、CMST 1.11%) に近いところまで、formulation cuts だけで届いた。— [arXiv:2511.22838](https://arxiv.org/pdf/2511.22838v2)
- MIPLIB での計測はない。
- 手間: 小〜中。2 値化された一般整数を検出し、フロー保存の行に MIR を直接当てる経路を足す。
- 当たる弱点: 一般整数のフロー・ロットサイズ型 (根のラウンドの上限で止まる型の lotsize など)。ENOMOTO の経路集約・MCF の材料選びと重なる。

**(4) Wang, Chen, Dai, "Efficient exact sequential lifting algorithm for binary knapsack set", arXiv:2602.22640, 2026 — 見込み △**
- 中身: 2 値 knapsack の逐次リフティングを、DP の配列ではなく支配リスト (dominance list) で厳密に行う。非整数の係数や大きな容量でも扱え、条件付きの縮約もある。配列の DP より速く安定と報告している。ソルバー全体の時間は計測していない。— [arXiv:2602.22640](https://arxiv.org/abs/2602.22640)
- 手間: 小〜中 (リフト関数の部品の置き換え)。
- 当たる弱点: ENOMOTO の lifted cover が遅い・弱い場合の部品になる。ただし (1) の結果では、厳密に持ち上げても密になって遅くなることがあり、効果は不明。

**(5) Maudet, Da Cunha, Danoy, "Interpretable Cutting Plane Selection for MILP Using Genetic Programming" (GPSCS), arXiv:2610.29311, 2026 — 見込み △**
- 中身: 遺伝的プログラミングで、カットと解く状況の特徴から記号式のスコアを進化させる。毎ラウンドに入れる本数は、上位から並べたスコアが統計的に有意に落ち込む点 ("score dropout") で決める。— [arXiv:2610.29311](https://arxiv.org/abs/2610.29311)
- 効果: SCIP の 7 つの問題クラスで、既定のカット選択より平均 6% 速い。NN の手法とカットなしと比べると約 2 倍。評価に使った問題は、学習に使った問題より平均 41 倍難しい。— [arXiv:2610.29311](https://arxiv.org/abs/2610.29311)
- MIPLIB 全体の汎用設定での評価ではない。
- 手間: 学習抜きで「スコアの落ち込みで本数を決める」部分だけなら小さい。
- 当たる弱点: ENOMOTO のカットの本数の決め方 (clique のシグモイドなど) と、根の止め方 (ROOTSTOP 系は全部閉じた)。

**(6) Roland, Sugishita, Forel, Emine, Fukasawa, Vidal, "A Hierarchy of Polyhedral Outer Approximations from Branch-and-Bound Trees", arXiv:2510.11497, 2025 — 見込み △ (理論)**
- 中身: 分枝の決定とノードごとの双対限界 1 つだけを使って、B&B 木から外側近似を 3 種作る (disjunctive、ネットワークフロー型、mixing 型)。後の 2 つの分離は最小費用流・最大流に帰着し、強多項式時間で解ける。Kılınç らの strong-branching inequalities を任意の深さに一般化した "star tree inequalities" も示した。— [arXiv:2510.11497](https://arxiv.org/abs/2510.11497)
- 要旨には計算での速さの報告がない。
- 当たる弱点: in-tree restart の前に、捨てる木から大域的に妥当な不等式を作って持ち越す、という使い方が考えられる (推測)。

**(7) 同じ形の問題を繰り返す設定や、学習が前提のもの — 見込み ✕**
- Becu, Dey, Qiu, Xavier, "Approximating the GMI Cut Closure Using Historical Data", arXiv:2411.15090, 2024: 右辺が格子に属する問題族では、有限個の集約の重みで GMIC の閉包が得られることを示した。過去の問題から集約の重みを選び、MIPLIB 2017 を摂動させた問題族で Gurobi (既定設定) を大きく速めた。— [arXiv:2411.15090](https://arxiv.org/abs/2411.15090)
- Guaje, Deza, Kazachkov, Khalil, "ML for Optimization-Based Separation of MIR Cuts", arXiv:2408.08449, 2024: MIR の集約に使う行を ML で絞る。同じ制約で費用だけが変わる問題族向けで、カット生成の時間は 30% 増える。— [arXiv:2408.08449](https://arxiv.org/abs/2408.08449)
- Zeng ほか, "Global Cut Selection (GCS)", arXiv:2503.15847, 2025: GNN と強化学習で、木全体でカットを選ぶ。— [arXiv:2503.15847](https://arxiv.org/abs/2503.15847)

**(8) 理論: カットとルート・木の配分**
- Shah, Dey, Molinaro, "Non-Monotonicity of Branching Rules with respect to Linear Relaxations", arXiv:2402.05213, 2024: 分数の変数だけで分枝する規則は、どれも単調でない (カットを足しても木が小さくなるとは限らない)。カットを 1 本足しただけで、full strong branching の木が指数的に大きくなる例がある。MIPLIB 2017 での実験では、カットで閉じたギャップが小さいと木の大きさの変化は読めず、増えることも多い。十分大きく閉じれば木は大きく減る。— [arXiv:2402.05213](https://arxiv.org/abs/2402.05213)
- Han, Kazachkov, "The Strength of Root Cuts in an Extended Abstract Branch-and-Cut Model", arXiv:2610.31774 / Optimization Online 2026-10: カット生成の時間を含む抽象モデルで、対称な分枝では、全カットをルートに置く木が最小時間の木の中にある。カットの強さが一定で時間の関数が有界なら、ルートだけにカットを置く最良の木は漸近的に最適になる。— [arXiv:2610.31774](https://arxiv.org/abs/2610.31774)
- Jiang, "Sharp Logarithmic Thresholds for Cut Schedules in an Abstract Branch-and-Cut Model", arXiv:2607.06343, 2026: 経路上で累積したカットの改善 C_k の、log k に対する比 γ で振る舞いが 3 つに分かれる。γ=0 なら、分枝とカットを組み合わせても純粋な分枝と同じ指数で木が大きくなる。— [arXiv:2607.06343](https://arxiv.org/abs/2607.06343)

### Inferences
- ENOMOTO にとって一番安い実験は、Hojny–Roy の「σ ≤ 4 の knapsack 行だけ、木の中で既存の cover・knapsack 分離を呼ぶ」こと (厳密な LCI はまだ入れない)。lifted cover の一括投入 (+3.0%) とは違い、対象の行を絞って木の中で使う点が新しい。
- Shah–Dey–Molinaro と Han–Kazachkov の結果は、「閉じる幅が小さいカットは、木を小さくする保証がない。ルートで強く閉じるカットに寄せる」という方向を支える。ENOMOTO で NODE_CUT_ADAPT・ZH_TRIAL の得失が問題ごとに分かれたことと矛盾しない。
- 新しいカット族で、MIPLIB 全体で汎用に数 % 以上を示した 2023〜2026 年の論文は、既知の Xu ほか以外に見つからなかった。大きな伸びは、構造に特化したもの (SCIP 10 の flower、Gurobi 13 の master knapsack など。どれも既出) から来ている。

### Gaps
- Hojny–Roy の改善は、SCIP の既定 (ルートだけ) を木の中の分離に変えた効果と、厳密な LCI の効果が混ざっている。HiGHS 系の分離器での再現はない。
- Kazachkov–Balas の解く時間への効果は、要旨からは確かめられなかった (本文は未読)。
- Wang–Chen–Dai と Roland ほかは、ソルバー全体の時間を報告していない (要旨の範囲)。

## 問 2: GPU-ML だけでない、分枝の改良 (新しいスコア、適応的・学習型、一般 disjunction) やノード選択・木探索、restart の戦略で、ソルバー水準の証拠がある最近の論文はどれか

### Takeaway
ソルバー水準の数字があり、GPU が要らないのは、Patel の discounted pseudocost (SCIP 9、難しい問題で −6〜−8%。中身は SCIP 10 の ancestral pseudocost と同じ発想) と、Adegbindin ほかの LP 状態の誘導 (退化した最適面で別の LP 状態を選ぶ。MIPLIB 130 問でノードの SGM 半減、解けた run が +102) の 2 本。ノード選択は、2024〜2026 年の論文がほぼ GNN・RL・LLM の学習型だった。非学習でソルバー水準の改善を示した論文は見つからなかった。restart も 2023 年以降の新しい論文は見つからなかった。

### Cited Findings

**(1) Patel, "Discounted Pseudocosts in MILP", arXiv:2407.06237, 2024 — 見込み ○ (概念は既出。下の注を参照)**
- 中身: x で分枝した子で、さらに y で分枝したときの LP の改善 (L_y − L_x) を、x の「1 段先の擬費用」PS1(x) にも {x} で割って記録する。DPS(x) = PS0(x) + γ·PS1(x)。γ は 0.2 にした (最適は 0.2〜0.5 と見ている)。PS0 か PS1 の片方でも信頼できない候補がある間は、通常の reliability branching に戻す。— [arXiv:2407.06237](https://arxiv.org/pdf/2407.06237)
- 計算結果 (SCIP 9.0、MIPLIB の 240 問 × 3 seed = 720 組) — [arXiv:2407.06237](https://arxiv.org/pdf/2407.06237)
  - 擬費用分枝との比較 (2 時間): 解けた数 323 → 326、時間比は全体 0.99、≥100 s で 0.96、≥1000 s で 0.92。ノード比は 1.01 (≥1000 s で 0.96)。
  - reliability 分枝との比較 (1 時間): 解けた数 345 → 348、時間比は全体 1.00、≥1000 s で 0.94。ノード比は 1.01〜1.03。
  - MINLP (507 組): 時間は中立、primal-dual integral は ≥1000 s で 0.92。
  - 著者自身が「改善は小さく、ノイズとも言える」と書いている。SCIP には入ったが既定 off。
- 注: survey_20261202 の表には「Ancestral pseudocosts (SCIP 10 §3.7.1)、γ=0.2、効果は記載なし」として概念だけがあり、`highsloss2_20261113` §D2d にも案だけがある。この論文はその効果の数字の出所になる。
- 手間: 小。履歴の配列を 1 本増やし、ノード LP の結果で親の分枝変数も更新する。
- 当たる弱点: 難しい問題での分枝の質。ENOMOTO の擬費用の単位の問題 (mip_survey B11) とは別の話。

**(2) Adegbindin, Dietrich, Pender, "Mitigating Performance Variability in MIP Solvers via LP State Steering", arXiv:2610.17268, 2026 — 見込み ○**
- 中身: ルートの LP の最適面が退化しているとき、どの基底や状態が木に渡るかは摂動・前処理・数値の経路で偶然決まる。しかし、渡った状態によって分数の形、効いている行、被約費用、分枝の候補が変わる。そこで、最適面上かその近くで別の LP 状態をいくつか作り、補助のソルバー環境で評価して 1 つを選ぶか、上位の候補を並列の portfolio として走らせる。— [arXiv:2610.17268](https://arxiv.org/abs/2610.17268)
- 効果 — [arXiv:2610.17268](https://arxiv.org/abs/2610.17268)
  - 合成の問題 (1000 組の seed) で、ばらつきの指標 WVS が 67% 減り、SCIP の既定よりノードが増えた例はなかった。
  - MIPLIB 2017 の 130 問 (1 問最大 50 seed) で、上位 5 つの方策を使うと、解けた run が 3,792 → 3,894、ノード数の SGM が 2,574.7 → 1,198.0、baseline で確実に解ける問題での WVS の中央値が −9%。
  - 注意: portfolio は並列に走らせるので、計算資源は増える。単一状態を選ぶ場合の数字は要旨にない。
- 手間: 中。ENOMOTO には最適面の別頂点・MPSEP・`OPTFACE_PARCUTS` の部品がある。候補の状態を短い試行で評価する部分が新しく要る。
- 当たる弱点: seed による揺れ (ENOMOTO の bench_method・fragility の記録) と、双対退化したルート。

**(3) Bayramoğlu, Nemhauser, Sahinidis, "Speeding Up MIP Solvers with Sparse Learning for Branching", arXiv:2604.00094 / Optimization Online 2026-04 — 見込み △**
- 中身: 約 101 個の変数の特徴に 2 乗項と積の項を加え、Lasso で正規化した強分枝スコアを回帰する。CPU だけで動き、パラメータは 297〜2,043 個で GNN の 4% 未満。— [arXiv:2604.00094](https://arxiv.org/html/2604.00094v1)
- 効果: Gasse らの 4 つの生成クラス (set cover、組合せオークション、施設配置、独立集合) の 3 つの大きさで、SCIP の既定より時間の幾何平均が約 1.1〜2.6 倍速い。独立集合の大では 1173 → 500 s。モデルはクラスごとに学習する。MIPLIB では評価していない。— [arXiv:2604.00094](https://arxiv.org/html/2604.00094v1)
- 当たる弱点: 強分枝の費用。ただし、汎用 MIP 向けにはクラスごとの学習が要るので、ENOMOTO の既定には向かない。

**(4) 一般 disjunction・新しい木探索の枠組み — 見込み ✕〜△**
- Dey, Moran, Xu, "Branching with a pre-specified finite list of k-sparse split sets for binary MILPs", arXiv:2408.05392, 2024: 2-sparse の split には、ほかを全部支配する有限のリストがある。k ≥ 4 では、どの有限リストも被覆数が ⌊k/2⌋ 以上になる。理論だけ。— [arXiv:2408.05392](https://arxiv.org/abs/2408.05392)
- Dimou, "A branch-and-filter method for MILP", arXiv:2610.32165, 2026: 非線形最適化の filter 法に倣い、ノードを受け入れる仕組みを持つ新しい木探索を提案し、O(ε^-1) の反復の上界を示した。数値実験はあるが、要旨には MIPLIB での速さの主張はない。— [arXiv:2610.32165](https://arxiv.org/abs/2610.32165)
- Pivi, Liu, Lodi, "First-Order Primal-Dual Repairs for Scalable Branch and Bound", arXiv:2610.26509, 2026: 一次法の途中の解は主双対とも実行不能だが、それを修復して妥当な主・双対限界を取り出す。どの反復でも刈り込みと早期の打ち切りができる。実問題で 1〜2 桁速く、GPU でさらに 1 桁速いと報告している。単体法ベースの ENOMOTO には、近似の双対から安全な限界を作る部分だけが参考になる (推測)。— [arXiv:2610.26509](https://arxiv.org/abs/2610.26509)

**(5) ノード選択: 学習型だけ — 見込み ✕**
- 2025〜2026 年のノード選択の論文は、ICLR 2025 の RL と GNN による選択 (BestEstimate で候補を前選別する)、DeepBound (arXiv:2601.16056)、Liu ほかの tree-aware contrastive learning (arXiv:2612.09777)、Evo-B&B (LLM で分枝とノード選択を共進化させる、arXiv:2610.22861) で、どれも学習型だった。— [ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/file/82f625a28d822d2748b9f5c4f9a89bb9-Paper-Conference.pdf)、[arXiv:2601.16056](https://arxiv.org/abs/2601.16056)、[arXiv:2612.09777](https://arxiv.org/abs/2612.09777)、[arXiv:2610.22861](https://arxiv.org/abs/2610.22861)

### Inferences
- discounted (ancestral) pseudocost は、ENOMOTO の擬費用の更新に数行足すだけで試せる。ただし、論文の改善は ≥1000 s の層でしか見えず、ENOMOTO の 58 問・短い時間制限のベンチでは揺れに埋もれやすい。長時間の部分集合で測る必要がある。
- LP 状態の誘導は、「退化したルートで、どの基底から木を始めるか」を選ぶことに当たる。ENOMOTO の最適面頂点の部品を流用できる。portfolio の形にすれば、ENOMOTO の bg スレッド・並列の枠組みとも合う (推測)。
- 一般 disjunction の分枝とノード選択では、2023〜2026 年に汎用ソルバーで使える非学習の新手法は見当たらない。この分野で ENOMOTO が取り入れられるのは、既出の Xpress・SCIP の報告にあるもの (重み付き幾何平均、PLSB など) が中心になる。

### Gaps
- restart の戦略 (in-tree restart の判定、restart をまたぐ情報の受け渡し) について、2023〜2026 年の新しい査読論文は見つからなかった。
- Hoen, Gleixner, "Analyzing the Numerical Correctness of Branch-and-Bound Decisions for MIP" (CPAIOR 2025, LNCS 15763:35–50) は題名と書誌だけを確認した。内容と数字は未確認。— [Springer](https://link.springer.com/chapter/10.1007/978-3-031-95976-9_3)
- Adegbindin ほかの、単一状態を選ぶ版 (並列しない版) の効果は要旨にない。

## 問 3: 時間の配分に使える、木の大きさの推定や探索の進み具合の測り方の最近の論文はどれか

### Takeaway
2023〜2026 年の新しい木の大きさの推定法は見つからなかった。使える基礎は、依然として Hendel ほか (IJOC 2022) の推定と Anderson ほか (AAAI 2019) の clairvoyant restart である。どちらも ENOMOTO の既存の記録には出ていない (grep で該当なし)。最近のものでは、Adegbindin ほかのばらつきの予測 (ルートの特徴から WVS を予測、2026) と、Han–Kazachkov のルートと木の配分の理論 (2026) が、時間配分の判断材料になる。

### Cited Findings
- Hendel, Anderson, Le Bodic, Pfetsch, "Estimating the Size of Branch-and-Bound Trees", INFORMS J. Computing (2022): B&B の木の大きさを推定する問題を扱い、MIP の手法と機械学習を組み合わせたオンライン推定を示す。一般の 2 値計画では、P=NP でない限り木の大きさを 2 倍以内で近似できないことを証明した。手法は SCIP 7 に入っている。— [ResearchGate](https://www.researchgate.net/publication/359873506_Estimating_the_Size_of_Branch-and-Bound_Trees) (検索結果の要約から。原文は未取得)
- Anderson, Hendel, Le Bodic, Viernickel, "Clairvoyant Restarts in Branch-and-Bound Search Using Online Tree-Size Estimation", AAAI 2019: 探索の進み具合をオンラインで測って残りの木を推定し、推定した残りのノード数で restart するかを決める。SCIP より良いと報告され、SCIP 7.0 から入っている。— [mlanthology](https://mlanthology.org/aaai/2019/anderson2019aaai-clairvoyant/)、[Monash](https://research.monash.edu/en/publications/clairvoyant-restarts-in-branch-and-bound-search-using-online-tree/)
  - 「MIPLIB 2017 で最大 20%」という数字は検索の要約にだけ出た。原文 (zib.de) はこの網から引けず、確かめていない。
- Özaltın, Hunsaker, Schaefer, "Predicting the Solution Time of Branch-and-Bound Algorithms for MIP", INFORMS J. Computing (2011): MIP gap の代わりに滑らかな進捗の指標を使い、二重指数平滑で解く時間を予測する。3 つのソルバーで、早い段階でも正確に予測できた。— [INFORMS](https://pubsonline.informs.org/doi/10.1287/ijoc.1100.0405) (古いが基礎)
- Adegbindin, Dietrich, Pender, Lodi, "When Solvers Get Moody: Quantifying and Predicting Performance Variability in MIP", arXiv:2610.12876, 2026 — [arXiv:2610.12876](https://arxiv.org/abs/2610.12876)
  - 時間・最終ギャップ・LP 反復・ノード数のばらつきを 1 つにまとめた指標 WVS を定義した。MIPLIB 2017 の多数の問題を各 100 回、4 時間制限で解いた。
  - 静的な特徴とルートの特徴から、木のモデルで WVS を予測した (MAE 0.058、Spearman 0.65)。効く特徴は、ルートの退化、行列の構造、係数の範囲、前処理の削減量。
  - この実験の中で、未解決だった neos-5045105-creuse を SCIP が 2 回の run で最適性まで証明した。
- Han, Kazachkov (arXiv:2610.31774) は、カットの生成時間を含むモデルで「ルートにカットを集める配分は、最小時間の木から大きく外れない」ことを示した。時間配分の理論的な裏付けになる。— [arXiv:2610.31774](https://arxiv.org/abs/2610.31774)

### Inferences
- ENOMOTO の in-tree restart の判定と、LCG・ヒューリスティック・木の時間配分には、SCIP 7 型の推定量 (tree weight、SSG、葉の頻度、ギャップ) を時系列で平滑化したものが、実装が最も軽い候補になる (推測)。新しい論文がないので、この部分は古い 2 本を読み直すのが近道。
- WVS の予測で効いた特徴 (ルートの退化など) は、LP 状態の誘導 (問 2 の (2)) を使うかどうかの判定にも使える (推測)。
- ENOMOTO のベンチは揺れの大きさが問題になっている (bench_method_20261106 など)。WVS は、評価の指標として取り入れる価値がある。

### Gaps
- 2023〜2026 年に、木の大きさの推定を新しくした論文や、それを restart・時間配分に使って MIPLIB で計測した論文は見つからなかった (arXiv API の abstract 検索と Web 検索の範囲)。
- Hendel ほか (2022) と clairvoyant restart (2019) の本文の数字は、zib.de・semanticscholar.org がこのセッションの網の外で確かめられなかった。

### 既出 (ENOMOTO の記録にあるため本文から外したもの)
- Turner, Berthold, Besançon, "A Context-Aware Cutting Plane Selection Algorithm for MIP", arXiv:2307.07322 (OR Proceedings 2023 で 2025 年刊、SCIP で MIPLIB 2017 −5%) → `analysis/cutsel_ens_20261110.md`
- Mexi, Shamsi, Besançon, Le Bodic, "Probabilistic Lookahead Strong Branching", arXiv:2312.07041 → `analysis/plsb_20261110.md`、survey_20261202
- Mexi, Berthold, Gleixner, Nordström, "Improving Conflict Analysis in MIP Solvers by Pseudo-Boolean Reasoning", arXiv:2307.14166 → `analysis/lcgbb_lit_20261211/README.md`
- Shah, Dey, "Improving Full Strong Branching Decisions…", arXiv:2507.09455 (重み付き幾何平均) → survey_20261202
- Turner ほか "Branching via Cutting Plane Selection", arXiv:2306.06050 → survey_20261202
- Turner ほか "Cutting plane selection with analytic centers and multiregression", arXiv:2212.07231 → cutsurvey_20261204
- Chen ほか aggregated implications arXiv:2607.04313、SCIP 9/10 の報告書 (2402.17702、2511.18580)、Para-B&B 2604.09556 → survey_20261202
- 依頼文で除外されたもの (Xu ほか 2502.01192、Dash–Goycoolea、local cuts、(l,S)、Lagromory、Turner ほかの adaptive 2202.10962、Mexi ほかの cut-based conflict 2410.15110) は扱っていない。
- Patel の discounted pseudocost (問 2 の (1)) は、論文は未出だが、概念は「SCIP 10 の Ancestral pseudocosts」として survey_20261202 に出ている。数字の出所として本文に残した。
