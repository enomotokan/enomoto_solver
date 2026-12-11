# MIP の主ヒューリスティクス (局所探索・LNS・fix-and-propagate・GPU/一次法・FP の後継・学習なしの適応的な予定) の最新論文 (2023〜2026) — ENOMOTO で未調査のもの

調べた日: 2026-12-11。文献のみ・計測なし。
既出の判定: `analysis/` と `docs/` の *.md を、各候補の第 1 著者の姓・題名の特徴語・arXiv 番号で grep した (末尾の「既出として除外したもの」を参照)。

## 評価の一覧 (未調査の候補だけ)

| 候補 | 有望さ (ENOMOTO にとって) | 手間 | 効きそうな弱点 |
|---|---|---|---|
| PDFP (Liu・Lu・Mazumder, arXiv 2611.03629, 2026) の CPU で使える部分: guarded 2 段 CPR と違反最小の丸め | 中〜高 | 小〜中 | 解なし 19 問のうち大規模 (rail01/02・ns1644855 など、FP が回り切らない型) |
| MT-FP (Wang ほか, arXiv 2612.07691, 2026): 複数軌道の FP を同じ行列で同時に | 中 | 中 | 解なし問題・最初の解の時間。4T の空きスレッドの使い道 |
| Scylla (Mexi ほか, arXiv 2307.03466, OR Proceedings 2023 / 2025 刊) | 低〜中 (HiGHS 経由で名前だけ既出) | 中 (PDLP が要る) | LP の重い大規模問題の最初の解 |
| Balans / ParBalans (Cai・Kadıoğlu・Dilkina, IJCAI 2025; Yilmaz ほか arXiv 2508.06736) | 低〜中 | 小 (既存 ALNS の調整) | 大きな gap の問題 (satellites2-40・brazil3 など)。解なし問題には効かない |
| LB-RELAX (Huang ほか, CPAIOR 2023) | 低 | 小 | 大きな gap の問題 (ただし Balans の表では SCIP より悪い) |
| GFORS (Wei・Liang, arXiv 2510.27117, 2025/2026) | 低 | 中〜大 | 大規模な set covering (rail01/rail02) の可能性のみ |
| NuPBO-DeepOpt+ (JAIR 2025) | 低〜中 | 小 (FJ2 の重みの細部) | 0-1 の時間割・勤務表型 (FJ2/Local-MIP の中身の改良) |

## Key Question 1: 2023〜2026 のヒューリスティクスで、MIPLIB 2017 の難問・未解決問題 (特に上の型) に新しい/最良の実行可能解を報告しているものはあるか

### Takeaway
2023〜2026 の主ヒューリスティクスの論文で、ENOMOTO の「600 秒・4 スレッドで解なし」19 問 (highschool1-aigio・physiciansched3-3・rail01/02 など) を名指しで「初めて解いた」と報告するものは見つからなかった。名前が挙がるのは supportcase22 だけ (Local-ILP 2023 の新記録、これは既出)。新しい GPU/FP 系 (PDFP・MT-FP) は大規模 MIPLIB 2017 の集計値のみで、問題名を出していない。

### Cited Findings
- MIPLIB 2017 の news の記録 (2023〜2026) は、solufile 26〜38 の更新数だけを載せ、寄せた人や手法を書かない。2023-07-28 の solufile 26 で「以前 infeasible とされた supportcase22 に実行可能解が見つかった」。2026-12-06 の solufile 38 は 101 件の暫定解の改善、2026-09-24 の 37 は 51 件、2026-01-26 の 36 は 40 件。highschool1-aigio・rail01・academictimetablesmall などはこの期間の news に名前が出ない — [MIPLIB 2017 News Log](https://miplib.zib.de/news.html)
- highschool1-aigio の MIPLIB の問題の頁は、最良の既知解として「解なし」を載せている (調べた時点) — [highschool1-aigio details](https://miplib.zib.de/instance_details_highschool1-aigio.html) (検索結果の要約による。頁は直接は開いていない)
- Local-ILP (2023, 既出) は 6 問の未解決問題で最良値を更新した (sorrell7・supportcase22・cdc7-4-3-2・ns1828997・scpm1・scpn2)、MIPLIB に受理済み — [Lin ほか arXiv 2305.00188](https://arxiv.org/abs/2305.00188)
- Local-MIP (CP 2024, 既出) は未解決問題で 4 件の新記録 — [LIPIcs CP 2024](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2024.19)
- 参考 (2022 で範囲外): MIP 2022 competition 向けのソルバの報告では、Gurobi も 10 分で highschool1-aigio・cryptanalysiskb128n5obj16・neos-1354092 の暫定解を見つけられなかった (検索結果の要約)。論文の要旨は「8 スレッドまで、スレッドごとに調整した別々の主ヒューリスティクス (ダイビング 3 種が最良) を回し、訓練の 19 問中 11 問で解を得た」 — [Almeida Silva ほか arXiv 2206.01857](https://arxiv.org/abs/2206.01857)
- PDFP の評価は MIPLIB 2017 の非零 10^6 以上の 142 問で、問題名の表は見えた範囲にない — [Liu・Lu・Mazumder arXiv 2611.03629](https://arxiv.org/html/2611.03629)
- MT-FP の評価は MIPLIB 2017 の 159 問 × 3 種で、問題名の記載はアブストラクトにない — [Wang ほか arXiv 2612.07691](https://arxiv.org/abs/2612.07691)

### Inferences
- 時間割・勤務表型 (highschool1-aigio・physiciansched3-3・gfd-schedule・academictimetablesmall・nursesched) の「最初の解」を直接扱う 2023〜2026 の汎用 MIP ヒューリスティクスの論文は、見た範囲では無い。これらは MIP の主ヒューリスティクスの文献よりも、CP-SAT・PB/MaxSAT・専用の時間割の局所探索の側に答えがある可能性が高い (CP/SAT 側の調べは analysis/satcp_survey_20261207 と並行の担当)。
- MIPLIB の solufile の更新は 2026 年に大きく増えている (40→51→101 件) が、誰が・何の手法で出したかは news から分からない。手法の手がかりには solufile の提出元を追う必要がある。

### Gaps
- MIPLIB の solufile 36〜38 の提出元・手法 (news に記載なし)。問題ごとの頁の「solution history」を個別に開けば分かる可能性があるが、今回は開いていない。
- highschool1-aigio・physiciansched3-3・rail02 などの、各論文の問題ごとの表 (PDFP の付録など) は見られなかった。HiGHS の研究 (arXiv 2609.22938、既出) の付録表 7 には highschool1-aigio・bab2・bab6・app1-2・cryptanalysiskb128n5obj16・academictimetablesmall・brazil3 の行があるが、PDF の文字抽出で値が取れなかった (既出なので深追いしていない)。

## Key Question 2: Feasibility Jump / Local-MIP より強い最近の局所探索・LNS はあるか、どれだけ強いか

### Takeaway
CPU の単体の局所探索で、Local-MIP (CP 2024 / AIJ 2025) をはっきり上回る 2025〜2026 の論文は見つからなかった (GPU Local-MIP・HiGHS の FJ→Local-MIP の 2 段・ReXi はどれも既出)。LNS 側の新顔は Balans (IJCAI 2025) で、SCIP の上で primal gap を 75% 以上下げるが、20 秒以内に初期解があることが前提で、解なし問題には効かない。

### Cited Findings
- **Balans** (Junyang Cai, Serdar Kadıoğlu, Bistra Dilkina, "Balans: Multi-Armed Bandits-based Adaptive Large Neighborhood Search for Mixed-Integer Programming Problems", IJCAI 2025, arXiv 2412.14382) — [arXiv](https://arxiv.org/html/2412.14382), [IJCAI 2025](https://www.ijcai.org/proceedings/2025/286)
  - 中身: MIP ソルバの上に乗るメタソルバ。8 種の destroy (Crossover・DINS・Local Branching・Mutation・Proximity・Random Objective・RENS・RINS) を、固定率違いで 16 の腕にし、多腕 bandit (ε-greedy・Softmax・Thompson) で選ぶ。repair はサブ MIP。受け入れは山登りか焼きなまし (温度 20→1)。事前学習なし。
  - 設定: D-MIPLIB 50 問と、MIPLIB 2017 hard のうち 20 秒以内に解のある 43 問 (H-MIPLIB)。SCIP 9 / Gurobi 11、1 スレッド、1 回の LNS は 1 分 (local branching は 2.5 分)、1 時間。
  - 数値: H-MIPLIB で primal gap 13.3% (SCIP) → 2.94% (Balans、TS・焼きなまし)、primal integral 514 → 244。D-MIPLIB で PG 2.11% → 0.49%、PI 105 → 53.8。最良の単一の近傍 (local_branching_25) は 9.73% / 485。94 問中 79 問で改善 (SCIP 内蔵 ALNS は 8 問、改善は 0.2% 未満)。
  - 腕の選ばれ方 (H-MIPLIB): RENS 31%・RINS 30.8%・Mutation 21%・Crossover 9.4%・Proximity 7.3%・Local Branching 0.6%。
- **ParBalans** (Alican Yilmaz, Junyang Cai, Serdar Kadıoğlu, Bistra Dilkina, "ParBalans: Parallel Multi-Armed Bandits-based Adaptive Large Neighborhood Search", arXiv 2508.06736, 2025): ソルバの中の並列と、アルゴリズムの並列 (複数の Balans) を組み合わせる。要旨は「難しい問題で Gurobi と競える」とだけで、数値はアブストラクトの頁に無い — [arXiv 2508.06736](https://arxiv.org/abs/2508.06736)
- **LB-RELAX** (Taoan Huang, Aaron Ferber, Yuandong Tian, Bistra Dilkina, Benoit Steiner, "Local Branching Relaxation Heuristics for Integer Linear Programs", CPAIOR 2023, LNCS 13884, arXiv 2212.08183): LNS の destroy で、local branching の ILP の代わりにその LP 緩和を解き、暫定解からの距離が大きい変数を貪欲に解放する。乱択の版 (-S・-R) もある。著者は「local branching と同程度の近傍をより速く」と主張 — [arXiv 2212.08183](https://arxiv.org/abs/2212.08183), [Springer](https://link.springer.com/10.1007/978-3-031-33271-5_7)
  - ただし Balans の表では lb_relax は H-MIPLIB で PG 24.2% / PI 778 と SCIP (13.3% / 514) より悪い — [Balans arXiv](https://arxiv.org/html/2412.14382)
- **NuPBO-DeepOpt+** ("Improving Local Search Algorithm for Pseudo Boolean Optimization", JAIR, 2025): PB の局所探索。LS-PBO・DeciLS-PBO・DeepOpt-PBO・NuPBO・DLS-PBO・OraSLS と比べ、それまで最良の DLS-PBO より最適解が 208 件多いと報告 (検索結果の要約。MIPLIB 別の数値は見ていない) — [JAIR](https://www.jair.org/index.php/jair/article/download/16626/27198/47946)
- (比較の基準・既出) Local-MIP は AIJ 版で「ほぼ全ての設定で FJ より強い」 — [Local-MIP, AIJ 348:104405 (2025)](https://www.sciencedirect.com/science/article/pii/S0004370225001249)。GPU 版 Local-MIP は CPU 版より実行可能解の数と平均 primal gap で上回る (221 対 188.67 解) — [Çördük ほか arXiv 2510.20499](https://arxiv.org/html/2510.20499)
- (範囲外・ML) Supervised LNS (La Rocca・Cordeau・Frejinger, arXiv 2501.10778, 2025) は ML で解放する変数を選ぶ。比較の乱択 LNS が「意外に強い」と報告 — [arXiv 2501.10778](https://arxiv.org/html/2501.10778v1)

### Inferences
- Balans の効き目の大半は「腕の数を増やす (固定率 25/50/75% を別の腕にする) + 焼きなましの受け入れ」で、bandit そのものは ENOMOTO の ALNS-CP の UCB と同類 (UCB の既定は既にある、`analysis/survey_20261202/README.md` の bandit の行)。取り込むなら (a) 固定率を腕に分ける、(b) 悪化解の受け入れ (焼きなまし) で LNS の参照解を動かす、の 2 点が小さく試せる。Balans の腕の選ばれ方 (RENS・RINS が 6 割) は、ENOMOTO の木の LNS の予算の問題 (`analysis/fable_mip_heur_cuts_20261012.md` H-A・H-B) を直す方が先、という既存の結論と整合する。
- 有望さ: Balans は低〜中 (大きな gap の satellites2-40・brazil3・nursesched・splice1k1 に効く可能性はあるが、1 回 1 分のサブ MIP を 1 時間回す設定で、600 秒の計測には重い)。LB-RELAX は低。NuPBO-DeepOpt+ は FJ2 の重み付けの細部 (既に NuPBO の正規化を `analysis/lsboost_20261202` で試作) の続きとして低〜中。

### Gaps
- 2025〜2026 に CPU の単体で Local-MIP を明確に上回ると主張する新しい MIP 局所探索の論文は、検索の範囲では見つからなかった。Cai グループの 2026 年の新作は alphaXiv の著者頁に名前があるが、中身を確かめられなかった。
- ParBalans の数値・NuPBO-DeepOpt+ の著者名と MIPLIB での数値は取れていない (アブストラクトの頁のみ)。
- Balans の H-MIPLIB 43 問の名前 (上の弱点の問題が入っているか) は確かめていない。
- dense segmentation で LNS の destroy を学ぶ論文 (arXiv 2609.22350) は ML なので対象外とし、中身は見ていない。

### 既出として除外したもの (grep で一致)
- FJ→Local-MIP の 2 段・Scylla・FPR を含む HiGHS の研究 (Spoorendonk arXiv 2609.22938): `analysis/survey_20261202/README.md`・`analysis/lsboost_20261202/README.md`・`analysis/fpr_20261110.md`
- FPR (Salvagnin・Roberti・Fischetti MPC 2025): `analysis/survey_20261202/README.md`・`analysis/fpr_20261110.md`
- ReXi (Mexi・Rehfeldt arXiv 2609.05954)、ParLS-PBO (CP 2024): `analysis/survey_20261202/README.md`
- GPU 主ヒューリスティクス / cuOpt (Çördük ほか arXiv 2510.20499): `analysis/survey_20261202/README.md`・`analysis/cuopt_20261202`
- CHAP (Tjusila ほか arXiv 2605.05086): `analysis/survey_20261202/README.md`
- PDLP 解による fix-and-propagate (Kempke・Koch arXiv 2503.10344)、Gurobi 14 (Rothberg arXiv 2607.14483): `analysis/survey_20261202/README.md`
- Local-ILP・Local-MIP AIJ 版・ParaILP: `analysis/survey_20261202/README.md`
- ViolationLS (CPAIOR 2024): `analysis/survey_20261202/README.md`
- DLS-PBO・NuPBO・AutoPBO (arXiv 2509.04007): `analysis/survey_20261202/README.md`・`analysis/lsboost_20261202/README.md`
- Feasibility Pump の改良 (Mexi・Berthold・Salvagnin EJCO 2023): `analysis/survey_20261202/README.md`
- bandit による LNS の選択 (Chmiela ほか CPAIOR 2023)・SCIP 9: `analysis/survey_20261202/README.md`
- MIPfeas ベンチマーク (Bussieck・Dirkse, GAMS 2026): `analysis/bench_pos_20261202/README.md`
- Scylla は上の HiGHS の行に名前が出るだけで、論文そのものは調べられていない (部分的に既出。下の Q3 に短く載せる)。

## Key Question 3: GPU や一次法の最近の MIP ヒューリスティクスで、CPU に持ち込める考えはあるか

### Takeaway
ある。2026 年後半の PDFP (FP の射影を PDHG で直接解く) は、大規模 MIPLIB 2017 で cuOpt より多く・速く最初の解を見つけ (568 回中 424 対 401、SGM10 113.4 秒 対 195.0 秒)、その丸め (LP で整数の座標を一括で固定する guarded CPR と、違反の増え方が最小の値を選ぶ丸め) は CPU の単体法の FP にそのまま持ち込める。MT-FP の「同じ行列で目的だけ違う FP 軌道を複数」も、4 スレッドの空き時間で使える形に直せる。

### Cited Findings
- **PDFP** (Ruofeng Liu, Haihao Lu, Rahul Mazumder, "PDFP: GPU-Accelerated Feasibility Pump via PDHG", arXiv 2611.03629, 2026-11-02) — [arXiv abs](https://arxiv.org/abs/2611.03629), [HTML](https://arxiv.org/html/2611.03629)
  - 中身: FP の射影 (L1 距離最小の LP) を、補助変数・補助制約なしで直接解く一次法 (restarted Halpern PDHG の加速線形収束を保つと証明)。丸めは FP 2.0 の CPR を速くしたもの。1 枚の GPU で種の違う 2 軌道を同時に回す。
  - 丸めの詳細: (1) guarded 2 段 CPR — LP 解で整数値の座標を一括で固定し伝播は 1 回、矛盾したら逐次 CPR に戻る。分数の変数を先にするか後にするかを 1 回決める。(2) 違反で選ぶ丸め — 各変数を、今の定義域の中で制約違反の増えが最小の整数値にする (同点は LP 値に近い方)。根の丸めの違反の総量が 5000 以上の回だけ有効にする。
  - 射影の許容誤差: 1e-2 から射影ごとに ×0.98、下限 1e-4。FP の flip 20、再出発の周期 100。
  - 設定: MIPLIB 2017 の非零 10^6 以上の 142 問 (純整数 53・混合 89、presolve は SCIP 10.0.3)、4 種で 568 回、1800 秒、H100。比較は FP 2.0 の参照実装 (Salvagnin・Mexi) + cuPDLPx 0.3.0 と cuOpt 25.10.1 (全ヒューリスティクス、最初の暫定解まで)。
  - 数値 (解けた回数 / SGM10 秒): FP 2.0+cuPDLPx 381 / 133.6、cuOpt 401 / 195.0、PDFP 1 軌道 419 / 117.5、PDFP 2 軌道 424 / 113.4。純整数では PDFP 2 軌道 194 / 31.3 (cuOpt 190 / 73.2)、混合では 230 / 226.6 (cuOpt 211 / 340.9)。2 軌道で +5 回。著者は「初期の計算実験」と断っている。
- **MT-FP** (Longfei Wang, Junyan Liu, Fan Zhang, Xianfei Jin, Zhuo Liu, Yuan Wang, Jie Sun, Xiaodong Luo, "A multi-trajectory feasibility pump with shared-matrix batched PDLP on Ascend neural processing units", arXiv 2612.07691, 2026-12-04、Computers & OR に投稿) — [arXiv](https://arxiv.org/abs/2612.07691)
  - 中身: 同じ根の緩和から複数の FP 軌道を走らせて整数の目標を多様にする。2 値・混合 2 値では射影 LP は行列が同じで目的だけ違うので、PDLP を束ねて SpMM (疎行列 × 密行列) で同時に解く。軌道ごとに刻み幅・primal weight・再出発・終了を別に持つ。
  - 数値: MIPLIB 2017 の 159 問 × 3 種 = 477 回、600 秒。8 軌道 (SpMM) 対 1 軌道 (SpMV): 実行可能になった回 136 → 148、両方解けた 132 回のうち 112 回で暫定解が良くなる、最初の解までの平均時間 −14.73 秒。8 軌道で SpMV を繰り返すだけだと暫定解は良くなるが平均時間は +3.32 秒、SpMM にすると完了する pump の回数が約 2 倍で平均時間 −23.99 秒。
- **Scylla** (Gioni Mexi, Mathieu Besançon, Suresh Bolusani, Antonia Chmiela, Alexander Hoen, Ambros Gleixner, "Scylla: a matrix-free fix-propagate-and-project heuristic for mixed-integer optimization", arXiv 2307.03466 (2023), Operations Research Proceedings 2023, Springer 2025, pp. 65–72) — [arXiv](https://arxiv.org/abs/2307.03466), [ZIB](https://opus4.kobv.de/opus4-zib/frontdoor/index/index/docId/9271)
  - 中身: FP の射影を行列分解なしの PDLP の近似解で、丸めを fix-and-propagate で行い、目的の重みを FP 風に更新する。LP の重い問題向け。
  - 数値 (検索結果の要約による): 解の数は FP と同程度 (2270 対 2268)、平均の上乗せ時間は 1.9 秒 (FP 0.02 秒)。LP が 60 秒を超える部分集合では 82 勝対 40 勝。
- **GFORS** (Ningji Wei, Jiaming Liang, "GFORS: GPU-Accelerated First-Order Method with Randomized Sampling for Binary Integer Programs", arXiv 2510.27117, v1 2025-10-31, v2 2026-09-23) — [arXiv](https://arxiv.org/abs/2510.27117)
  - 中身: 連続緩和を一次法で動かしつつ、その点から実行可能性に寄せた乱択サンプリングで 2 値の候補を束で作る。等式は TU な書き換えと専用のサンプリングで扱う。大域最適の保証はない。
  - 評価: set cover・ナップサック・max-cut・3 次元割当・施設配置。著者は「小・中規模では厳密ソルバが総じて強く、大規模では同じ時間で解の質が同程度で速いことが多い」と書く。数値はアブストラクトに無い。
- (参考・範囲外) GPU で B&B のノードを並列に作る PaNGEA (arXiv 2610.03090) は検索で見えたが、主ヒューリスティクスではないので見ていない — [arXiv 2610.03090](https://arxiv.org/pdf/2610.03090)
- 総説として、Berthold・Lodi・Salvagnin の本 "Primal Heuristics in Integer Programming" (Cambridge University Press, 2025, doi:10.1017/9781009574792) が出ている (HiGHS の研究の文献表 [13] による。本そのものは見ていない) — [arXiv 2609.22938 の文献表](https://arxiv.org/pdf/2609.22938)

### Inferences
- **PDFP の丸め (有望さ 中〜高、手間 小〜中)**: ENOMOTO の FP は単体法で射影を解くので、射影の一次法の部分は要らない。持ち込めるのは丸めの 2 点。(1) LP で整数の座標を一括で固定し伝播 1 回、失敗したら逐次に戻る guarded CPR は、大規模で FP の 1 回の丸めが重い問題 (trento1 で FP 1 回 44.7 秒、`analysis/mip_primal_weakness_20261016.md`) の時間を減らせる見込み。(2) 違反の総量が大きい回だけ「違反の増えが最小の値」へ丸める規則は、FJ の jump 値の計算とほぼ同じ部品で書ける。ただし PDFP の評価は非零 10^6 以上の大規模問題に限られ、時間割型の名指しの結果はない。
- **MT-FP (有望さ 中、手間 中)**: CPU では「同じ行列・目的だけ違う LP」は単体法の暖機 (primal simplex で基底を使い回す) で安く解けるので、根の LP の後に k 本 (例えば 2〜4 本) の FP 軌道を種と flip の規則を変えて回す形が自然。MT-FP の数値 (8 軌道で 136→148 回、最初の解 −14.7 秒) は「軌道を増やすと多様性で解ける回が増える」ことの証拠になる。ENOMOTO の 4T では FJ と Local-MIP のスレッドがあるので、解なしが続くときだけ 1 本を FP の別軌道に割り当てる案が考えられる。
- **Scylla・GFORS (有望さ 低)**: 単体法の LP が速く解ける問題では FP と差が小さい (2270 対 2268)。LP が 60 秒を超える型 (ENOMOTO の弱点では rail01/rail02・ns1644855 など) に限れば意味があるが、PDLP の実装が要る。GFORS は set cover の大規模で効く可能性があるだけで、MIPLIB の数値がない。
- 全体として、解なし 19 問の多くを占める時間割・勤務表型 (等式の多い割当構造) に効くと名指しで示した GPU/一次法の論文はない。これらの型には LCG・CP-SAT 型の探索と、局所探索の解を phase に使う組み合わせ (既出) の方が筋がよいと考える。

### Gaps
- PDFP の問題ごとの結果 (rail01/02・ns1644855・square47 などの大規模問題が入っているか) は見えた範囲になかった。142 問の名前の一覧も確かめていない。
- MT-FP の 159 問の内訳・問題名は見ていない (アブストラクトのみ)。
- Scylla の数値は検索結果の要約に拠り、論文の表は直接確かめていない。
- cuOpt の 2026 年の新しい技術報告 (25.10 以降の MIP ヒューリスティクスの変更) は見つけられなかった。
- 学習なしの「ヒューリスティクスの適応的な予定」で 2024〜2026 の新しい論文は、Balans 以外に見つけられなかった (SCIP の bandit・ReXi・HiGHS の研究は既出)。
- depositonce.tu-berlin.de (TU Berlin の学位論文 "The two faces of mixed-integer programming: primal and dual progress"、主ヒューリスティクスの章を含む可能性) はこのセッションの網の設定で開けなかった。開くにはそのホストを許可する必要がある。
