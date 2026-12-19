# 並列 MIP・衝突解析・対称性・汎用分解の最新論文 (2023〜2026、ENOMOTO 向けの選別)

調べた日: 2026-12-11。外のサイトからは読むだけにし、プロジェクトを特定できる情報は送っていない。
主に arXiv の要旨 (export.arxiv.org の API、arxiv.org の検索と HTML 版) と Web 検索の結果で確かめた。
`link.springer.com`・`research.google`・`api.crossref.org`・`dblp.org` はこのセッションの網の設定で届かなかった。そのため、Springer の論文 (CPAIOR・MPC) は要旨や数字を一次情報で確かめていない (該当箇所に【未確認】と書いた)。

評価の記号: **高** = ENOMOTO の弱点に直接効き、手間に見合う見込み / **中** = 条件付き / **低** = 参考程度。
各論文が「既出」かどうかは、`analysis/`・`docs/` の *.md で第一著者の姓と題の特徴語を grep して確かめた (既出のものは各節の末尾に回した)。

---

## Q1. 2023〜2026 の論文で、並列 MIP のスケーリング (共有メモリ、4〜16 スレッド) が改善したと報告しているのはどれで、効いた仕組みは何か

### Takeaway
共有メモリで 4〜16 スレッドの MIP の速さを新しく示した論文 (2023〜2026) は、既出の Para-B&B・ReXi・HiGHS 以外には見つからなかった。
新しく見つかったのは「並列の使い方」に関する周辺の論文で、ENOMOTO の 1T→4T が 1.25 倍しかない問題に最も直接効きそうなのは次の 2 本。
(a) **根の LP の状態 (退化した最適面上の別基底) を変えて走らせるポートフォリオ** (Adegbindin ほか 2026)。
(b) **LCG の木を分けて並列化し、trail を共有する** (Davies & Stuckey、CPAIOR 2025)。

### Cited Findings

**[1] Adegbindin, Dietrich, Pender, "Mitigating Performance Variability in Mixed-Integer Programming Solvers via LP State Steering", arXiv:2610.17268 (2026-10)** — https://arxiv.org/abs/2610.17268 — 評価 **高**
- 核心: MIP の木は根の LP の「下界」だけでなく「状態」(どの最適基底か) を受け継ぐ。退化した最適面の上やその近くで別の LP 状態を作り、補助の環境で評価して 1 つを選ぶか、候補の状態のポートフォリオを並列に走らせる。基底によって分数の形・効いている行・被約費用・分枝候補が変わり、それが木の大きさのばらつきの源になる、という主張 — [arXiv 要旨](https://arxiv.org/abs/2610.17268)
- 数字:
  - 人工の 1 問で、1,000 組の種について重み付きばらつき指標 (WVS) が 67% 減った。既定の SCIP に対してノード数が悪化した例はなかった。
  - MIPLIB 2017 の 130 問 (1 問あたり最大 50 組の種) では、top-five 方策で次のとおり。
    - 解けた回: 3,792 → 3,894
    - 記録されたノード数の shifted geomean: 2,574.7 → 1,198.0
    - 基準で安定して解ける問題での WVS の中央値: −9%
  - — [arXiv 要旨](https://arxiv.org/abs/2610.17268)
- 手間: **小〜中**。ENOMOTO は自前の双対単体法を持つので、最適面の上で被約費用 0 の列をピボットして別の最適基底を作れる。
  - 4 スレッドのうち racing 段階の各スレッドに違う根の基底を持たせる形なら、木の共有の仕組みは変えなくてよい。
- 効く弱点: 4T の伸びの悪さ (racing・木の分割で各スレッドの探索が多様にならない)、計測のばらつき。
- 注意: 指標は主にノード数とばらつきで、壁時計の並列の速さは要旨にない。2026 年の単著系のプレプリントで、追試はない。

**[2] Davies, Stuckey, "Parallelising Lazy Clause Generation with Trail Sharing", CPAIOR 2025 (LNCS)** — 評価 **中〜高** (LCG スレッドの観点)
- 核心: CP-SAT を探索木の分割で並列化する。
  - 割り当てた worker の節の集まりがその部分木に合わないと見えたら、仕事 (部分木) を別の worker に付け替える (job reassignment)。
  - trail を共有する。
  - work stealing と embarrassingly parallel search (EPS) を真似できる "Buffered Work Stealing" も示す。
  - — [Google Research の書誌ページ (検索結果の抜粋による)](https://research.google/pubs/parallelising-lazy-clause-generation-with-trail-sharing/)
- 数字: 「標準のポートフォリオ・節の共有を補い、中程度の worker 数で MiniZinc Challenge の問題での CP-SAT の性能を改善した」という要旨の記述だけ。倍率は確かめられていない — 同上【未確認: 本文は research.google・link.springer.com とも届かず】。
  - Springer の章の DOI は 10.1007/978-3-031-90653-4_3 と推定されるが、【未確認】。
- 手間: **中〜大**。ENOMOTO の LCG スレッドは今 1 本で、B&B の横で走る。
  - 「木の部分木を LCG 側にも配る」「LCG の節の集まりが合わない部分木は別の worker に回す」という発想は、B&B のノード溜めと LCG の分担を決める参考になる。
- 効く弱点: LCG スレッドと B&B の間の仕事の分け方、スレッドの使い道。

**[3] Wang, Liu, Zhang, Wei, Tang, Sun, Luo, "N2N: A Parallel Framework for Large-Scale MILP under Distributed Memory", arXiv:2511.18723 (2025-11、v4)** — https://arxiv.org/abs/2511.18723 — 評価 **低〜中**
- 核心:
  - B&B のノードを分散の計算ノードに写す。
  - 決定的なモードには、スライド窓で仕事の生成と求解の順を決める方法を使う。非決定的なモードもある。
  - 空いた資源を CP 探索と汎用の主ヒューリスティクスで埋める。
  - 適応的な求解と、通信の最適化も扱う。
  - 土台のソルバーとして SCIP と HiGHS を組み込んだ — [arXiv 要旨](https://arxiv.org/abs/2511.18723)
- 数字:
  - 非決定的な N2N-SCIP は、1,000 MPI プロセスで速さ 22.52 倍 (Kunpeng) と 12.71 倍 (x86)。ParaSCIP の 1.98 倍・2.08 倍速い。
  - 決定的なモードでも ParaSCIP より大きく良い — 同上
- 手間: 分散メモリの枠組みなので、そのままは使えない。使えるとしたら「空いた worker に CP 探索を回す」考え方だけ。
- 効く弱点: 4 スレッドでの空き時間の使い道。ただし 4 スレッドでの数字は要旨にない。

**[4] Dai, Chen, "Serial and Parallel Two-Column Probing for Mixed-Integer Programming", arXiv:2408.16927 (2024-08)** — https://arxiv.org/abs/2408.16927 — 評価 **中**
- 核心:
  - probing を 1 列ずつではなく 2 列の組で仮に固定し、より強い含意の限界と衝突を得る。
  - 並列版は、組 1 つあたりの強さを少し捨てる代わりに、試す組の数を大きく増やす。
  - — [arXiv 要旨](https://arxiv.org/abs/2408.16927)
- 数字: 逐次の試作は MIP Workshop 2024 Computational Competition (新しい前処理) で 1 位 — 同上。並列版の具体的な倍率は要旨にない。
- 手間: **中**。前処理の段階では 4 スレッドのうち補助スレッドの手が空きやすいので、組の probing をそこに割り振る形が考えられる。
- 効く弱点: 前処理・根の段階で並列資源が遊ぶこと。衝突 (含意) を増やして LCG に渡す材料にもなる。

**[5] Blin, Gualandi, Maes, Lodi, Stellato, "Batched First-Order Methods for Parallel LP Solving in MIP", arXiv:2601.21990 (2026-01)** — https://arxiv.org/abs/2601.21990 — 評価 **低**
- 核心: PDHG をバッチ化し、強分枝や限界の強化で出る多数の関連した LP を GPU でまとめて解く。行列×行列の演算で速くする — [arXiv 要旨](https://arxiv.org/abs/2601.21990)
- ENOMOTO は CPU だけなので、当面は使えない。「強分枝を GPU で全部やる」という方向を示す参考。

**補足 (SCIP 10 の UG)**
- SCIP Opt. Suite 10.0 の報告 §8 の UG の変更は、FiberSCIP で並列に走らせる Pseudo-Boolean の応用の追加だけ。並列の速さの数字はない。
- §12 では PB Competition 2024 の 1,207 問で、SCIP が 759 問、FiberSCIP が 776 問を解いた — [arXiv:2511.18580 HTML](https://arxiv.org/html/2511.18580v1)

### Inferences
- 4 スレッドで 1.25 倍しかない ENOMOTO に今いちばん安く試せそうなのは [1] の「根の基底の多様化」。
  - FiberSCIP の racing (既出) や Carvajal ほか (既出) は「設定」で多様化した。これに対して [1] は、同じ設定のまま LP の状態だけで木の形を変える。
  - そのため、設定を変えることによる各スレッドの性能低下を避けつつ、ばらつき (外れ) を救える可能性がある (推測)。
- [2] の「節の集まりが部分木に合わないなら付け替える」は、ENOMOTO の LCG スレッドの成果を帰属させる問題と同じ方向にある。lcgbb_lit で「先行例なし」とした credit attribution に近い先行例の候補 (推測。本文未読)。

### Gaps
- 2023〜2026 に、共有メモリの 4〜16 スレッドで木を分ける MIP の速さの表を新しく示した論文は、既出 (Para-B&B・ReXi・HiGHS v1.15/1.16) 以外には見つからなかった。
  - Gurobi・Xpress・COPT の並列の内部を述べた新しい論文もなかった。
  - mipx の GitHub issue に「Gurobi・CPLEX は共有の衝突の溜めと決定的なコミット順でほぼ線形」という主張があるが、出典のない開発者の主張なので採らない — [mipx issue #126](https://github.com/spoorendonk/mipx/issues/126)
- [2] の倍率・worker 数・実験の詳細は、本文が届かず確かめられていない。

### 既出 (主表から除いたもの)
- Para-B&B (Zhang ほか、arXiv 2604.09556): `analysis/survey_20261202/README.md`
- ReXi (Mexi–Rehfeldt、arXiv 2609.05954): 同上
- HiGHS の並列 MIP: 同上
- FiberSCIP・Xpress (Berthold ほか)・Carvajal ほか: `analysis/parpapers_20261204/`
- UG・racing ramp-up (SCIP 8.0 の報告): `analysis/lcgbb_lit_20261211/`
- sunny-cp2・Gottwald ほか: 同上

---

## Q2. 衝突解析・学習 (MIP、MIP–CP の混成) の新しい論文で、既知のもの (Achterberg 2007、Witzig ほか、Mexi ほか 2023/2024、Baauw ほか CP 2025) を越えるものはどれか

### Takeaway
2023〜2026 の MIP の衝突解析の主な流れは、Mexi ほか (PB 推論・cut-based) と、それを SCIP 10 に載せたことに尽きる。ここを越える新しい MIP 向けの論文は見つからなかった。
新しいものとして挙げられるのは周辺の 2 本だけ。
- 並列の LCG (上の Q1 [2]、Davies & Stuckey 2025)
- 対称性の推論と最適性の推論をまとめて証明する体系 (van Doornmalen ほか)。対称性に依存する学習の正しさの土台になる。

### Cited Findings

**[6] van Doornmalen, Eifler, Gleixner, Hojny, "A proof system for certifying symmetry and optimality reasoning in integer programming", arXiv:2311.03877 (2023-11)** — https://arxiv.org/abs/2311.03877 — 評価 **中** (速さではなく正しさの土台)
- 核心:
  - Bogaerts–Gocht–McCreesh–Nordström (2022) の 0-1 向けの証明体系を、非有界の変数・連続変数を含む MIP に一般化した。
  - 対称性の処理・カット・前処理を同じ枠で証明する。
  - 実行可能領域を変える判断の間の一貫性を、解の集合の上の 2 つの推移的関係と、新しい「consistent branching trees」の概念で保つ — [arXiv 要旨](https://arxiv.org/abs/2311.03877)
- 数字: 速さの数字はない (証明の体系の論文)。
- 効く弱点:
  - ENOMOTO では、orbital fixing・orbitope と衝突解析 (dual proof)・LCG の節が共存している。
  - 「対称性に依存して導いた事実を、どの範囲で共有してよいか」を決める理論の候補になる。
  - lcgbb_lit が「見つからなかった」とした「Global/Below(U)/対称性依存を一つの型体系として明示する」文献に最も近い (推測)。
  - 過去の LexRed との併用で誤答が出た件 (survey_20261202、2026-11-18 に既定から外した) の再発防止にも参考になる。
- 手間: 実装ではなく設計の参照。証明ログまで作るなら大。

**(Q1 [2] Davies & Stuckey 2025 も、LCG の節・trail の共有としてここに入る)**

### Inferences
- MIP の衝突解析そのものは、Mexi ほかの cut-based (ENOMOTO の `CUTCONF` は −0.4% で揺れの範囲) が今の到達点。
  - ENOMOTO の伸びしろは「衝突の作り方」より「共有と正しさの管理」(スレッド・LCG・対称性をまたぐ共有) にある、と見るのが文献から見て自然 (推測)。

### Gaps
- 2024〜2026 の CP・CPAIOR で、LP を持つ LCG・MIP の衝突解析の新しい論文を個別に探したが、検索では見つからなかった。CP 2025・CPAIOR 2025/2026 の目次は Springer・Dagstuhl の側にあり、今回は全部を当たれていない。
- 機械学習で衝突を選ぶ・捨てる論文 (2023〜2026) は見つからなかった。

### 既出 (主表から除いたもの)
- Mexi ほか CP 2023 (arXiv 2307.14166)、Mexi ほか cut-based (arXiv 2410.15110、IJOC 2025): `analysis/lcgbb_lit_20261211/`・`analysis/survey_20261202/`
- Witzig ほか 2017/2021、Witzig & Gleixner 2021、Achterberg 2007: 同上
- Baauw ほか CP 2025 (LLG)、Devriendt ほか 2021 (Exact)、IntSat、Mexi ほか PB with SCIP (arXiv 2501.03390): 同上
- Rapid Learning (Berthold ほか 2010・2019): 同上
- Bogaerts ほか JAIR 2023 (certified dominance and symmetry breaking): `analysis/lcgbb_lit_20261211/`

---

## Q3. 対称性の処理の新しい論文 (既知の van Doornmalen–Hojny の統一枠組み以外) で、効果を報告しているのはどれか

### Takeaway
新しく ENOMOTO に関係しそうなのは、次の 2 本。
- **Orbitopal Fixing in SAT** (Anders・Codel・Heule 2026): 単位節だけを足す静的な対称性の処理で、学習ソルバーとぶつからない。LCG スレッドへの持ち込みに直接効く。
- **stringent SST cuts** (Hojny ほか 2023)
最大の効果を報告している DRCR (van der Hulst 2026) は、ENOMOTO で既に実装・既定化している (既出)。

### Cited Findings

**[7] Anders, Codel, Heule, "Orbitopal Fixing in SAT", arXiv:2601.16855 (2026-01)** — https://arxiv.org/abs/2601.16855 — 評価 **中〜高** (LCG スレッド向け)
- 核心:
  - MIP の orbitopal fixing を SAT に移した。
  - 対称性による推論を、単位節だけを静的に足す形にした。これで、学習の発見的手法 (VSIDS など) を乱さず、下流の遅れを最小にする。
  - substitution redundancy の証明体系で短い証明書を出す。
  - satsuma に実装した — [arXiv 要旨](https://arxiv.org/abs/2601.16855)
- 数字: 「対称性の多い問題で一貫して速くなり、ほかでの悪化は無視できる」(要旨の記述のみ。倍率は未確認) — 同上
- 手間: **小〜中**。ENOMOTO は orbitope の検出と orbital fixing を既に持つ。
  - その結果を LCG スレッドに「根で確定する単位の固定」として渡すだけなら小さい。
  - LCG の学んだ節との両立 (対称性で消した解を節が前提にしない) は [6] の枠で確かめる。
- 効く弱点: LCG スレッドが対称な部分を何度も探す無駄。B&B 側の orbitope と LCG 側の扱いの食い違い。

**[8] Hojny, Jäger, Pfetsch, Verschae, "The Impact of Symmetry Handling for the Stable Set Problem via Schreier-Sims Cuts", arXiv:2311.06085 (2023-11)** — https://arxiv.org/abs/2311.06085 — 評価 **低〜中**
- 核心:
  - SST cuts は一意でなく、作り方で求解が変わる。
  - 汎用の SST cuts を足すと、整数包の分離が NP 困難になりうる (完全グラフの部分族でも)。
  - **stringent SST cuts** という作り方は、分離を多項式に保つ。
  - SST clique cuts は完全な線形記述を与える。
  - SST cuts に基づく前処理も示した。
  - — [arXiv 要旨](https://arxiv.org/abs/2311.06085)
- 数字: 「計算実験で stringent SST cuts が他の方法を支配した」(要旨の記述のみ。倍率は未確認) — 同上
- 手間: **小**。ENOMOTO には Schreier を使う部分群の扱いがある (`analysis/symdyn_20261110.md`)。SST の「軌道の代表の選び方」を stringent 型に変えるだけ。
  - ただし主に stable set (packing) 型の構造向け。
- 効く弱点: 行だけの対称性の発見的処理と、衝突グラフ (clique) との相性。

**[9] Hojny, Roy, "A Framework for Handling and Exploiting Symmetry in Benders Decomposition", arXiv:2511.22251 (2025-11、IPCO 2026 で発表と参考文献に記載)** — https://arxiv.org/abs/2511.22251 — 評価 **低** (Benders を入れる場合のみ)
- 核心:
  - Benders の主問題とオラクルの両方の対称性を写すグラフの族を作る。
  - 通常の対称性の処理を Benders に適用できるようにした。
  - 対称な Benders カットをまとめて分離・集約し、強化する。どれもオラクルを呼ぶ回数を大きく減らす。
  - bin packing とスケジューリングで評価した — [arXiv 要旨](https://arxiv.org/abs/2511.22251)

**[10] While, Chen, "QUBO Formulations for MIP Symmetry Detection", arXiv:2512.15070 (2025-12)** — 評価 **低**
- 量子機械向けの対称性の検出の定式化。MIPLIB 2017 で資源量を見積もっただけ — [arXiv 検索結果](https://arxiv.org/search/?query=symmetry+mixed+integer+programming&searchtype=all)

**[11] Hojny, Liberti, "A computational comparison of handling distance constraints in MINLP", arXiv:2605.02305 (2026-05)** — 評価 **低**
- MINLP の最小距離制約の限界強化と回転の対称性 — 同上

### Inferences
- ENOMOTO の対称性は、B&B 側 (orbital fixing・orbitope・DRCR) は文献の水準にかなり近い。
- 弱いのは「LCG スレッドへの対称性の持ち込み」と「対称性に依存する知識の共有の正しさ」で、[7] と [6] がそこに当たる (推測)。

### Gaps
- [7] と [8] の具体的な倍率は、要旨にしかなく確かめられていない。
- MIP 向けの新しい orbitope 系の伝播 (2024〜2026) は SCIP 10 の報告 (§3.3) 以外に見つからなかった。SCIP 10 の報告の §3.3 には性能の数字がない — [arXiv:2511.18580 HTML](https://arxiv.org/html/2511.18580v1)

### 既出 (主表から除いたもの)
- van der Hulst "Folding MILPs and Reflection Symmetries" (DRCR、arXiv 2603.12136): `analysis/drcr_20261110.md` で実装・既定化済み
- Hojny "Detecting and Handling Reflection Symmetries" (arXiv 2405.08379、MPC 18, 2025) と SCIP 9/10 の反転: `analysis/reflsym_20261112.md`・`analysis/survey_20261202/`
- Anders・Schweitzer・Stieß "Engineering a Preprocessor for Symmetry Detection" (sassy、arXiv 2302.06351): `analysis/sassy_20261110/survey.md`・`analysis/sympre0_20261111.md`
- van Doornmalen–Hojny の統一枠組み (arXiv 2211.01295): `analysis/survey_20261202/`
- Chu ほか 2014 (LCG と対称性): `analysis/lcgbb_lit_20261211/`

---

## Q4. 汎用 MIP での DW の自動検出・branch-and-price (2023〜2025 の GCG の進展、DW 再定式化の強さ) について、通常の MIP に勝つのはどんな時かを報告する最近の研究は何か

### Takeaway
2023〜2026 に「汎用の DW が分枝カットより MIPLIB 全体で速い」と示した論文は見つからなかった。
最近の研究は、どちらも「当たる問題を選べ」を支持している。
- **どの制約族を凸化すると限界が上がるかの選び方** (Lian ほか 2026: LP の双対による先読み・言語モデル + 段階的探索。GCG の検出器より速い分解を選んだ)
- **DW が効かない条件** (Kolter ほか 2025: 主問題が強く退化し、限界がほとんど上がらない)
GCG 4.0 (SCIP 10) の変更は、価格付けの並列化と IPColGen で、計算の数字は報告されていない。

### Cited Findings

**[12] Lian, Chen, Qin, Chen, Zhang, Teo, "Do Language Models Know Which Constraints Belong Together?", arXiv:2611.05726 (2026-11、v4)** — https://arxiv.org/abs/2611.05726 — 評価 **中** (検出の「選び方」の理論と、言語モデルを使わない予測器)
- 核心:
  - DW の候補は、評価のたびに列生成を 1 回まわす費用がかかる。
  - 制約族が「組で凸化したときだけ」限界を上げる場合 (ロットサイズ・ネットワーク設計・施設配置) は、限界だけを見る方法では最悪 k^w 回の評価が要ることを証明した。
  - 予測が e 個外れるなら、e を知らない段階的探索で Θ(k^e) に減る。
  - 予測器は 2 つ:
    - **最適 LP 双対での先読み** (変数を共有しない族の組では 0 になる)
    - 言語モデル (JointDW で段階的探索により検証する)
  - — [arXiv 要旨](https://arxiv.org/abs/2611.05726)
- 数字:
  - MIPLIB-NL の限界を上げられる 10 モデルのうち 3 つ、ベンチマークの 59 問すべてに、そうした組がある。
  - 族が最大 16 の人工モデルで、言語モデルが 252 回中 249 回、真の組を最初に挙げた。
  - ベンチマークの問題では、言語モデルが選んだ分解の方が GCG の検出器の分解より速く解けた — 同上
- 手間: ENOMOTO にとっては「LP 双対の先読み」で候補の制約族を絞る部分が使える (言語モデルは不要)。全体の DW 実装 (価格付け・分枝・安定化) は **大**。
- 効く弱点: 「DW 検出をするなら、どの族を凸化するか」の判断基準。

**[13] Kolter, Grunow, Kolisch, "On Branch-and-Price for Project Scheduling", arXiv:2501.04563 (2025-01)** — https://arxiv.org/abs/2501.04563 — 評価 **中** (やめる判断の材料)
- 核心:
  - 資源制約つきプロジェクトスケジューリングでは、DW + branch-and-price がほとんど効かない。
  - 理由: 再定式化した主問題は強く退化していて列生成が遅い。多くの問題で LP 緩和が元の定式化と同じか、わずかに強いだけで、実行時間が大きく増える。
  - 理論と計算実験の両方で示した — [arXiv 要旨](https://arxiv.org/abs/2501.04563)
- 効く弱点: 汎用の DW 検出の「入れない判断」。根で DW の限界の伸びが小さい・主問題が退化する兆しがあれば打ち切る、という規則の根拠。

**[14] Yamin, van Hoeve, Ralphs, "Dantzig-Wolfe and Arc-Flow Reformulations: A Systematic Comparison", arXiv:2602.22589 (2026-02)** — https://arxiv.org/abs/2602.22589 — 評価 **低〜中**
- 核心:
  - DW と arc-flow (決定図・動的計画の型) の LP 緩和は同じ双対の限界を与える。
  - どちらかの空間の有効不等式が、強さを失わずに他方へ移る条件を示した。
  - VRPTW で同条件で比べると、arc-flow は収束が速い。特に部分問題が強く緩和されているか低次元のときに有利。DW は主問題が小さいままのときに効率が良い — [arXiv 要旨](https://arxiv.org/abs/2602.22589)
- 効く弱点: 汎用の DW の代わりに「部分問題が小さい次元の動的計画になる構造」を arc-flow (拡張定式化) としてコンパクトに入れる、という別の道の根拠。列生成のない拡張定式化なら、ENOMOTO の B&C の枠に入れやすい (推測)。

**[15] SCIP Optimization Suite 10.0 (Hojny, Besançon, ほか、arXiv:2511.18580, 2025-11) の GCG 4.0 の部分** — https://arxiv.org/html/2511.18580v1 — 評価 **低〜中**
- 内容:
  - 分解の新しいデータ構造とファイル形式を入れた。
  - 価格付けのソルバーを足した (GCG・HiGHS・Cliquer、§4.5)。
  - 拡張定式化の変数の上での分枝・カットを支える。
  - 価格付けを並列化した (§4.6。`pricing/masterpricer/nthreads`。非決定的になるので既定は 1 スレッド)。
  - IPColGen (§4.7。集合被覆・詰め込み・分割の主問題向けの LNS の matheuristic、既定 off) を入れた。
  - 分解の点数付け (§4.8) がある。
  - — [arXiv:2511.18580 HTML](https://arxiv.org/html/2511.18580v1)
- 数字: GCG 4.0 の計算結果は報告に含まれていない — 同上
- GCG 4.0 は SCIP Opt. Suite 10.0.0 として 2025-11-24 に公開され、ライセンスは Apache 2.0 に変わった — [SCIP のメーリングリスト](https://listserv.zib.de/pipermail/scip/2025-November/005075.html)

**[16] Kothari, Luedtke, Marshall, "Aggregated Column Generation for Two-Stage Stochastic Mixed-Integer Programs", arXiv:2610.19181 (2026-10)** — 評価 **低**
- 非予見制約を集約して DW の列生成を速くし、標準の DW の限界を取り戻す方法も示した — [arXiv 検索結果](https://arxiv.org/search/?query=Dantzig-Wolfe+reformulation&searchtype=all)
- 汎用 MIP ではなく 2 段の確率計画向け。

**背景 (2023 年より前。範囲外だが「いつ勝つか」の根拠として要る)**
- Bergner, Caprara, Furini, Lübbecke, Malaguti, Traversi "Partial Convexification of General MIPs by Dantzig-Wolfe Reformulation" (Optimization Online 2010、のち Math. Prog. 2015)
  - 境界つきブロック対角の構造を LP ファイルから自動で検出し、部分凸化と列生成で LP 緩和を解く。
  - 0-1 動的ナップサックと MIPLIB2003 で、DW は思われているより汎用の道具として役に立つと結論した — [Optimization Online](https://optimization-online.org/?p=11346)
- Bastubbe, Lübbecke, Witt "A Computational Investigation on the Strength of Dantzig-Wolfe Reformulations" (SEA 2018)
  - 小さな問題で全部の DW 再定式化の緩和を解くと、実際に出る双対の限界の値はごく少数だった。
  - 教科書的な再定式化で凸化される型の制約ほど効果が大きい — [SEA 2018 PDF](https://www.or.rwth-aachen.de/files/research/publications/sea2018-alldecomps.pdf)・[Dagstuhl](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.SEA.2018.11)
- Bonami, Salvagnin, Tramontani "Implementing Automatic Benders Decomposition in a Modern MIP Solver" (IPCO 2020)
  - 整数変数を主問題に、連続変数を部分問題にして、部分問題を独立なブロックに分ける。
  - 分解に向く問題の集まりで、CPLEX の既定の分枝カットより約 5 倍速い — [Optimization Online](https://optimization-online.org/2019/12/7506/)・[PDF](https://www.dei.unipd.it/~salvagni/pdf/CPXbenders.pdf)
- 「A data driven Dantzig–Wolfe decomposition framework」(Math. Prog. Comp., DOI 10.1007/s12532-022-00230-4)
  - 求解のログから学習して分解を作り、点数を付ける 2 段の検出で、自動分解の従来法を上回る。
  - MIPLIB の無作為の分解 3.1 万件以上のデータセットを提供した、という検索結果の記述がある — [検索結果の Springer 書誌](https://dx.doi.org/10.1007/s12532-022-00230-4)【未確認: 著者名・巻号は Springer が届かず確かめられていない】
- Kruber, Lübbecke, Parmentier "Learning When to Use a Decomposition" (CPAIOR 2017)
  - DW 再定式化が役立つかを問題ごとに予測する — [IP Paris の書誌](https://researchportal.ip-paris.fr/en/publications/learning-when-to-use-a-decomposition/)

### Inferences
- 文献から見て、汎用の DW は「平均で勝つ」道具ではない。
  - 2022 年の総説の要約として「平均では結果はまちまち」という記述も検索結果にあった。ただし原典は未確認。
  - DW が勝つのは、次の 3 つが揃う問題に限られる。
    1. 境界つきブロック対角の構造がある。
    2. 凸化する族が限界を実際に上げる ([12]・Bastubbe ほか)。
    3. 主問題が強く退化しない ([13])。
- ENOMOTO が DW 検出を考えるなら、順番は次のようにするのが手間と危険に見合う (推測)。
  1. 構造の検出 (ブロック・連結の行)
  2. 根で LP 双対の先読み ([12]) か、小さな列生成で限界の伸びを測る
  3. 伸びが小さければ捨てる ([13])
  4. 部分問題が低次元の DP なら arc-flow の拡張定式化を B&C にそのまま足す ([14])
  - 完全な branch-and-price は、この「当たる問題」が 60 秒の計測の組に何問あるかを数えてからにする。
- 自動 Benders は、CPLEX の報告 (5 倍) が「分解に向く問題の集まり」でのものなので、MIPLIB の一般の組では効く問題が少ないと見る (推測)。

### Gaps
- 2023〜2026 に、GCG (3.5〜4.0) と SCIP の分枝カットを MIPLIB 2017 の上で比べた計算結果は見つからなかった。SCIP 9・10 の報告にも GCG の性能の数字はない。
- 汎用 MIP ソルバーの中で自動 Benders を新しく評価した 2023〜2026 の論文は見つからなかった。
- data-driven DW の論文の著者・数字は、Springer が届かず確かめられていない。

### 既出 (主表から除いたもの)
- 該当なし (`analysis/`・`docs/` には GCG・DW・Benders の調査がない。cutsurvey_20261204 に「Benders 型の強化は今回調べていない」とあるだけ)
