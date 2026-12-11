# MIP の前処理・MIP 内の LP 解法・数値の安全性に関する最近の論文 (2023–2026)

調べた日: 2026-12-11。検索 (WebSearch) と arXiv の要旨・本文 (WebFetch) による。
有望度は ENOMOTO (Rust、自前の双対単体法、HiGHS 型の前処理、LCG と B&B の併走、CPU のみ) から見た目安で、
★★★ = すぐ効く見込みがある、★★ = 条件つき・一部を取り入れる、★ = 参考程度、とした。
既出の確認は analysis/・docs/ の *.md を、筆頭著者の姓・題名の特徴語・arXiv 番号で grep した (既出の一覧は最後の問いの Gaps にまとめた)。

## 問い 1: 2023–2026 年に MIPLIB 型の集合で速くなったと報告した前処理の論文はどれか

### Takeaway
2023–2026 年で MIPLIB の時間を数字で示した新しい MIP 前処理の論文は、ほぼ Chen ほか (含意の集約、HiGHS で −4%) と van der Hulst–Walter (TU による implied integer) だけで、どちらも既出だった。
未調査のもので MIP に関わるのは、前処理の手順の順序を学習する ORDO (数字は要旨に無い) くらいで、残りは LP 向けの軽い前処理 (PSLP・cuPSLP) なので、ENOMOTO の MIP への効果は小さいと見る。

### Cited Findings
- **ORDO** — Zehuan Chen, Chunhe Song, "ORDO: Operation-level Round-aware Dynamic Ordering for MIP Presolve", arXiv:2610.11294, 2026-10 — [arXiv](https://arxiv.org/abs/2610.11294)
  - 考え方: 前処理の各手順 (action) の順序を、自己回帰の系列生成として学習する。既定の順はほとんどの分野でほぼ一つに決まるが、順を人為的に入れ替えると解く時間の分布の裾が「数倍まで」広がる、と報告している。実際に使うときは、候補の系列を並行に走らせて一番速いものを残す (sequence racing)。SCIP のソースを改造して実装している。
  - 数字: 要旨には「見ていない分野で zero-shot の速さの向上」とあるだけで、何 % かと集合の大きさは書かれていない (本文は読んでいない)。
  - 実装: 学習部は ENOMOTO の方針から外れる。ただ「前処理の順で裾が数倍変わる」という観察は、HiGHS 型の前処理の順の感度を、seed を変えたときの振れとして測る動機になる。
  - 有望度: ★ (学習は重い。順の感度を測るきっかけとしてだけ使える)
- **PSLP** — Daniel Cederberg, Stephen Boyd, "Presolving for GPU-Accelerated First-Order LP Solvers", arXiv:2604.23951, 2026-04 — [arXiv](https://arxiv.org/abs/2604.23951)
  - 考え方: 少数の単純な LP 前処理の規則を丁寧に実装すると、Gurobi の前処理が減らす量の大部分を、ずっと安く取り戻せる。C 製の PSLP として公開され、cuPDLPx・cuOpt・HPR-LP に組み込まれた。
  - 数字: 要旨は、cuPDLPx の時間全体が「大きく速くなる」と言うだけで、数字は無い。
  - 有望度: ★ (LP 専用。ENOMOTO の LP 前処理 (presolve/stuffing.rs など) と規則の集合を比べるときの参考になる)
- **cuPSLP** — Cederberg, Boyd, "GPU-Accelerated Presolving for Linear Programming", arXiv:2609.16182, 2026-09 — [arXiv](https://arxiv.org/abs/2609.16182)
  - 数字: 前処理の時間 (シフト付き幾何平均) が、PSLP に比べ Mittelmann の LP ベンチで 1/11、GAMS の大規模 LP で 1/42。減らせる量は PSLP と同程度。PSLP そのものも、商用の前処理より数倍速いとしている。
  - 実装: GPU が前提。ただ「逐次に見える縮約から並列性を引き出し、負荷の偏りを避ける」という設計は、CPU のスレッド並列にした前処理 (ENOMOTO は前処理が逐次) にも使える可能性がある。
  - 有望度: ★

### Inferences
- MIPLIB の MIP で前処理を速くする新しい論文は、既出の Chen ほか・van der Hulst–Walter・SCIP 10・PaPILO 3 のほかに、数字のある有力なものは見つからなかった。ENOMOTO の前処理の改善は、既出の案 (含意の集約・TU による implied integer) を実装して測るほうが、新しい論文を探すより実りがあると見る。
- ORDO の「手順の順で裾が数倍広がる」が正しければ、ENOMOTO の前処理のループの順 (どの縮約を何回まわすか) が、性能の振れの源の一つになりうる。これは推測で、ENOMOTO では測っていない。

### Gaps
- ORDO の速さの数字と使った問題の集合は、要旨に無く、本文を読んでいない。
- 「数値的に難しい問題向けの前処理」と「MIP の並列の前処理」で、2023–2026 年に MIPLIB の数字を出した論文は見つからなかった (PaPILO 2022 [arXiv:2206.10709](https://arxiv.org/abs/2206.10709) が並列の前処理の基準で、既出)。
- 支配 (dominance) の新しい縮約で、PaPILO 3 (既出) 以外に 2023 年以降の論文は見つからなかった。

## 問い 2: MIP の中の LP (warm start・双対単体法・分解・crossover) を良くする最近の論文、根で一次法 (PDLP など) を使う論文はどれか

### Takeaway
2023–2026 年の新しい成果は、ほぼ GPU と一次法 (PDHG・PDLP) の側に集まっている。双対単体法の LU の更新や、ノードでの再最適化といった CPU の単体法の中身について、新しい論文は見つからなかった。
CPU だけの ENOMOTO にすぐ効きそうなものは少なく、取り入れやすいのは次の二つだと見る: (a) Rothberg の crossover 2 本 (根の LP が重い大規模な問題で、IPM・PDLP からの crossover を改める)、(b) CostStart の「反復の回数でなく線形代数の仕事量で warm start を評価せよ」という観察。

### Cited Findings
- **BatchLP** — Nicolas Blin, Stefano Gualandi, Christopher Maes, Andrea Lodi, Bartolomeo Stellato, "Batched First-Order Methods for Parallel LP Solving in MIP", arXiv:2601.21990, 2026-01 — [arXiv](https://arxiv.org/abs/2601.21990), [HTML](https://arxiv.org/html/2601.21990v1)
  - 考え方: 互いに関係する多数の LP (強分岐の各子・OBBT) を、PDHG で GPU 上でまとめて解く。行列とベクトルの積を何度も繰り返す代わりに、行列と行列の積にまとめる。cuOpt 26.02 で、既定の強分岐 (複数のスレッドで双対単体法を 200 ピボットまで回す) の代わりとして組み込まれている。
  - 数字: 完全強分岐の 1 回で、8 スレッドの双対単体法に比べ 12.0 倍 (Combinatorial Auctions)・34.6 倍 (Set Covering)・80.8 倍 (MIS)・488.5 倍 (Facility Location)。OBBT (NN 検証の 20 問) では、逐次の Gurobi 13 の双対単体法に比べ平均 25.7 倍。
  - MIPLIB 2017 で BatchLP が勝つのは一部だけ: cod105 で 1251.7 倍、chromaticindex512-7 で 176 倍、fast0507 で 16.9 倍、qap10 で 15.4 倍など。ほかの MIPLIB の問題では、28 スレッドの双対単体法のほうが速い。
  - MIP 全体の時間の数字は出していない (qap10 は「予備的」とだけ書かれている)。
  - 有望度: ★ (GPU が要る。CPU のみの ENOMOTO では、cod105 型の大きく密な強分岐のときだけ参考になる)
- **Lu & Yang の総説** — Haihao Lu, Jinwen Yang, "An Overview of GPU-based First-Order Methods for Linear Programming and Extensions", arXiv:2506.02174, 2025-06 — [arXiv](https://arxiv.org/abs/2506.02174)
  - 内容: cuPDLP を中心に、PDHG・restart・前処理 (preconditioning)・加速の工夫と、商用ソルバとの比べを整理した総説。新しい手法の論文ではない。
  - 有望度: ★ (背景を知るための資料)
- **Concurrent Crossover** — Edward Rothberg, "Concurrent Crossover for PDHG", arXiv:2510.24429, 2025-10 — [arXiv](https://arxiv.org/abs/2510.24429)
  - 考え方: PDHG の解から、並行に走らせる crossover で高精度の基底解を得る。PDHG の収束が遅いので、どこまでの精度で止めるかを利用者が選ばずに済ませたい、という問題意識。
  - 数字: arXiv の要旨には数字が無い。検索の要約には「全体で平均 25–50% 速くなる」とあったが、本文で確かめていない (未確認)。
- **Backing PDHG into a Corner** — Edward Rothberg, arXiv:2511.13894, 2025-11 — [arXiv](https://arxiv.org/abs/2511.13894)
  - 考え方: 基底の構築・dual push・primal push・後片付けの 4 段からなる crossover で、crossover の手数を多くのモデルで大きく減らす。ただし 1 手あたりの費用が増えて、相殺される場合もある (検索の要約による。本文は読んでいない)。
  - 有望度 (Rothberg の 2 本): ★★。ENOMOTO には IPM + crossover と、ROOTLP_BOTH・race3 (根の LP の競走) がある (docs/crossover.md、analysis/fable_ex10_dual_two_stage_20261006.md)。ex10 では crossover に約 47 秒かかっていた。根の LP が重い問題で、crossover の push の順と並行化を見直す材料になる。
- **CostStart** — Felix Parker, Danielle A. Ripsman, Emmett Springer, Kimia Ghobadi, "Learning Warm Starts for the Simplex Method from Measured Solver Cost", arXiv:2610.20892, 2026-10 (v2 は 2026-11) — [arXiv](https://arxiv.org/abs/2610.20892)
  - 考え方: 基底を予測する学習器が 1 つ (25 種の LP で共有) と、warm start の設定を選ぶ小さな方策からなる。方策は、反復の回数ではなく、計測した CPU 命令数で学習する。
  - 数字:
    - 予測器だけで、双対単体法の反復は約 2/3 減るが、時間は約 1/3 しか減らない。
    - 同じ LP の異なる開始点で、log の解く時間の分散のうち、ピボットの回数で説明できるのは 71%、命令数では 98.5%。
    - 最適基底との重なりとピボットの回数が同じ 2 つの開始点でも、線形代数の仕事量は √m に比例する倍率まで違いうる、と証明している。
    - 学習した種類の LP では時間がおよそ半分になる。新しい種類の LP では、既定の開始点より遅い。
  - MIP の中での評価は無く、単独の LP を対象にしている。
  - 有望度: ★ (学習の部分)。ただ「反復の回数 ≠ 時間」の観察は、ENOMOTO の bg_lp_work・bound_step などの仕事量の計測を、反復の回数でなく FTRAN・BTRAN の nnz で数えることを支持する。
- **HiPO** — Filippo Zanetti, Jacek Gondzio, HiGHS の新しい内点法 (arXiv:2508.04370, 2025-08) — [arXiv](https://arxiv.org/abs/2508.04370)
  - LP の論文で、MIP は扱っていない。HiPO の実装は analysis/ipmprof_20261204 ですでにコードで比べ済みなので、論文の要旨は確かめていない。

### Inferences
- GPU を使わない限り、PDLP 型の一次法は、MIP の根や木の LP では ENOMOTO の双対単体法の代わりにはならない。BatchLP の MIPLIB の結果も、多くの問題で 28 スレッドの双対単体法が勝っている。根の LP が非常に大きい問題 (ex10 型) の crossover の改良だけが、CPU でも効く見込みがある。
- ノードでの再最適化・LU の更新・warm start の新しい論文が無いので、ENOMOTO の L4・L8・L9・L13 (analysis/mip_survey_20261011.md) などの課題は、論文より HiGHS・SoPlex のコードを手本にするのが現実的だと見る。

### Gaps
- 2023–2026 年の、CPU の双対単体法 (LU の更新・hypersparse の解法・DSE の重み・bound flipping) を MIP の中で速くする論文は、検索 (1 回) では見つからなかった。出てきたのは 2015–2018 年の Huangfu–Hall の仕事だけだった。
- Rothberg の 2 本の数字は本文で確かめていない。
- PDLP の解で根の LP を warm start した後、MIP 全体がどう変わるかを MIPLIB で測った論文は見つからなかった。PDLP をヒューリスティックの指針にする Kempke–Koch と Rothberg arXiv:2607.14483 は既出。

## 問い 3: MIP の数値の許容誤差・安全な実行可能性を扱う最近の論文はどれか (ENOMOTO の誤答: 定義域 1e9 の列に極小の係数)

### Takeaway
一番直接に効くのは、Hoen–Gleixner の B&B の判断を exact に検証する研究と、Borst–Eifler–Gleixner の安全な丸めによる伝播の 2 本で、どちらも ★★★ とした。
両者を合わせると、「葉での刈り込みと実行不能の判定を、安い safe bounding で確かめる」「伝播の境界を、向きを決めた丸め (directed rounding) と係数の大きさに応じた余裕で出す」の 2 点が、ENOMOTO の誤答対策の筋の良い候補になる。
MIP-DD は、誤答の再現例を小さくする道具として、すぐ役に立つ。

### Cited Findings
- **Hoen & Gleixner** — Alexander Hoen, Ambros Gleixner, "Analyzing the numerical correctness of branch-and-bound decisions for mixed-integer programming", arXiv:2412.14710, 2024-12 (v3 は 2025-04) — [arXiv](https://arxiv.org/abs/2412.14710), [HTML v2](https://arxiv.org/html/2412.14710v2)
  - 考え方: LP ベースの B&B (SCIP 9.3 + SoPlex 8.0) の 3 種の判断を、後から exact な算術で確かめる。3 種は、解を整数実行可能と認めること・LP を実行不能とすること・部分木を劣るとして刈ることで、これらを「弱い/強い」誤りに分ける。
  - 確かめ方は段階的: 浮動小数での確認 → safe bounding → 有理数の再構成 → 基底の exact な LU → exact な LP (SoPlex)。浮動小数の確認だけで、葉の 93.76% (FPEasy) から 99.69% (NumDiff) が片づく。
  - 数字:
    - FPEasy (57 問) で誤った判断があったのは 2 問 (dano3_4 は少し劣った解、vpm2 は答えは正しい)。
    - NumDiff (50 問、係数の範囲が広い・条件が悪い) では、約半数に誤りが 1 つ以上あった (完全に正しいのは 25/50 と 27/50)。
    - 実行不能の誤り (葉を実行不能とするが、exact には実行可能) は、alu10_9 で 46 個。
  - 原因として挙げているのは、既定の feastol 1e-6 でわずかに実行不能な解を受け入れ、その解で刈り込むことと、上下限の無い変数 (safe bounding が効きにくく、上限の無い問題では浮動小数での確認の成功が 65.18% に落ちる)。
  - feastol を 1e-9 にすると解の誤りは大きく減ったが、ノードが増えて、別の問題 (blend2) が確かめられなくなった。
  - 「大きな上下限」「極小の係数」を、原因として名指しはしていない。
  - 実装: safe bounding (双対の値と上下限から、向きを決めた丸めで、LP の下界の確かな値を出す。Neumaier–Shcherbina 型) を、刈り込みと実行不能の判定のたびに呼ぶ。双対単体法の解からすぐ計算でき、O(nnz) で済む。
  - 弱点への効き: 定義域 1e9 の列では、y^T A の誤差が 1e9 倍に増幅されて誤った刈り込みが起きやすい。safe bounding は、まさにこの増幅を上下限込みで評価する。
  - 有望度: ★★★
- **Borst, Eifler, Gleixner** — Sander Borst, Leon Eifler, Ambros Gleixner, "Certified Constraint Propagation and Dual Proof Analysis in a Numerically Exact MIP Solver", arXiv:2403.13567, 2024-03 — [arXiv](https://arxiv.org/abs/2403.13567)
  - 考え方: exact な MIP ソルバの中に、制約の伝播と dual proof の解析を、安全な丸めで入れる。結果は証明つきで正しく、速さは浮動小数の実装に近い。
  - 数字: exact な SCIP で、MIPLIB 2017 benchmark が 23% 速くなった (基準は exact な SCIP の旧版で、浮動小数の SCIP ではない)。
  - 実装: ENOMOTO の境界の伝播 (と LCG の説明) に、次の 2 つを入れる。
    - 活動量 (activity) の上下限を、向きを決めた丸めで計算する。
    - 新しい境界を緩める側に丸める。
  - 弱点への効き: |a|·1e9 のような巨大な寄与と極小の係数が混ざる行での、誤った境界の締め付けと、誤った節 (LCG) を防ぐ。dual proof の部分は、ENOMOTO の Farkas からの衝突節の安全化にも使える。
  - 有望度: ★★★
- **MIP-DD** — Alexander Hoen, Dominik Kamp, Ambros Gleixner, "MIP-DD: A Delta Debugger for Mixed Integer Programming Solvers", arXiv:2405.19770, 2024-05 (v5 は 2025-04) — [arXiv](https://arxiv.org/abs/2405.19770), [HTML v5](https://arxiv.org/html/2405.19770v5)
  - 考え方: 誤答を再現したまま、問題を自動で小さくする (9 種の modifier を決まった順に適用する)。
  - 数字: SCIP の MIP に関わる修正 51 件のうち 24 件に貢献した。根本的な誤りは、多くの場合 1 時間以内に数変数・数制約まで縮む。PaPILO で probing の境界の許容誤差の扱いの誤りも見つけている。
  - 実装: ENOMOTO の誤答の再現例に対して、MPS を削る delta debugging を Python で書けばよい (MIP-DD は SCIP のインタフェースに依存しており、そのまま使えるかは未確認)。
  - 速さは直接には変わらないが、誤答の原因探しを速くする。有望度: ★★
- **Learning To Scale (背景、2021 年)** — Timo Berthold, Gregor Hendel, "Learning To Scale Mixed-Integer Programs", AAAI-21, 35:3661–3668 — [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/16482), [Optimization Online](https://optimization-online.org/2020/12/8166/)
  - 考え方: 標準のスケーリングと Curtis–Reid のスケーリングのどちらを使うかを、数値の誤りの起きやすさ (attention level) を予測して選ぶ。Xpress 8.9 (2020-05) から既定で使われている。
  - 数字: 数値の誤りが大きく減り、双対単体法の性能も上がった (要約による。具体的な % は確かめていない)。
  - 有望度: ★★ (学習を使わなくても、「係数の範囲が広い問題では Curtis–Reid に切り替える」という規則だけで取り入れられる)

### Inferences
- ENOMOTO の誤答 (定義域 1e9 × 極小の係数) は、Hoen–Gleixner の分類では、「わずかに実行不能な解を受け入れる」か「誤った刈り込み・実行不能の判定」のどちらかに当たる見込みが高い。どちらに当たるかを、まず safe bounding と exact な確認で切り分けるのがよいと考える。
- 速さを落とさずに入れられる順は、次のとおりと見る。
  1. 葉の刈り込みのときに safe bounding をかける (浮動小数のまま、仕事量は O(nnz))。
  2. 伝播で、向きを決めた丸めと、係数と上下限の積の大きさに比例した余裕を取る。
  3. 解を受け入れるときに、相対の feastol で確かめる (|a_j|·|x_j| の大きさで正規化する)。
  これは推測で、ENOMOTO で計測したものではない。
- LCG の節は exact な前提で使い回されるので、浮動小数の誤った境界が節に入ると、木全体に広がる。Borst ほかの安全な伝播は、ENOMOTO では SCIP より重要度が高い可能性がある。

### Gaps
- 「巨大な上下限 × 極小の係数」に絞って、MIP の誤答の原因と対策を論じた 2023–2026 年の論文は見つからなかった。
- exact な SCIP 10 の数字 (通常版の約 10 倍遅い) は既出の調査にあり、今回は追っていない。
- CP 2026 の、VIPR の証明書を外付けで作る論文 (SCIP より証明書が平均 14.4 倍小さい。[LIPIcs CP 2026](https://drops.dagstuhl.de/storage/00lipics/lipics-vol379-cp2026/LIPIcs.CP.2026.52/LIPIcs.CP.2026.52.pdf)) は、著者と題名を確かめていない。
- 既出として本表から外したもの:
  - Chen ほか arXiv:2607.04313 (含意の集約)
  - van der Hulst–Walter arXiv:2504.07209 (Implied Integrality)
  - SCIP Optimization Suite 10 arXiv:2511.18580
  - PaPILO arXiv:2206.10709 (PaPILO 3 を含む)
  - Kempke–Koch arXiv:2503.10344
  - Rothberg "Using a MIP Solver as a PDHG-Based MIP Heuristic" arXiv:2607.14483
  - Spoorendonk "Presolve heuristics in HiGHS" arXiv:2609.22938
  - GPU 主ヒューリスティクス arXiv:2510.20499
  - Liu–Lu "A New Crossover Algorithm for LP Inspired by the Spiral Dynamic of PDHG" arXiv:2409.14715 (docs/crossover.md)
  - HiPO (Zanetti–Gondzio arXiv:2508.04370、analysis/ipmprof_20261204 でコードを比べ済み)
  - Cheung–Gleixner–Steffy VIPR arXiv:1611.08832
  - Mexi ほか (衝突解析)
