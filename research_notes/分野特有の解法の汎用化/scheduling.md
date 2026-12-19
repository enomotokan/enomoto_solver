# スケジューリング・時間割・勤務表の解法を汎用 MIP (LP ベースの B&C + LCG) に移せるか (2026-12-11 調べ)

対象の弱点: MIPLIB 2017 の highschool1-aigio・physiciansched3-3・gfd-schedulen180f7d50m30k18・triptim1 で 600 秒・4 スレッドで解なし、
nursesched-medium-hint03・academictimetablesmall で大きなギャップ。

調べ方の注意: 今回の環境では link.springer.com・orbit.dtu.dk・core.ac.uk・tidel.mie.utoronto.ca が名前解決できず開けなかった
(Journal of Scheduling・Annals of OR・C&OR の本文は読めていない)。arXiv と miplib.zib.de は開けた。読めなかった論文は検索結果の要約だけで書き、そう明記する。

## 問い 1: どのスケジューリング特有の技法が大きく効くか、その根拠は

### Takeaway
時間割・勤務表の競技会 (ITC 2011・ITC 2019) と XHSTT のベンチマークで最良を持つのは、**MIP ソルバを部品にした fix-and-optimize (問題の添字 = クラス・教員・日などで分けた大近傍) の matheuristic** と、
MaxSAT/CP を使った LNS である。累積資源の伝播 (edge-finding・energetic reasoning) や累積の lifting は RCPSP/job-shop の **双対側 (下界・証明)** では大きく効くが、
**最初の実行可能解を見つける効果は弱い** (Sidorov 2026 で primal integral は一貫して良くならない)。

### Cited Findings

**A. 時間割の競技会と最良の手法**
- ITC 2019 (大学の授業時間割) は DSU/DSUM チーム (Holm, Mikkelsen, Sørensen, Stidsen) が優勝した。
  - 手法は Fix-and-Optimize の matheuristic で、agh-fal17 を除く全問で最良解を見つけた。
  - 2 位 (Rappos ほか 2019) も「前処理を強めた MIP」。3 位 (Gashi, Sylejmani) は焼きなまし。
  - 優勝チームは問題を縮める前処理も公開している。
  - 出典: [Ceschia, Di Gaspero, Schaerf, "Educational Timetabling: Problems, Benchmarks, and State-of-the-Art Results", arXiv 2201.07525 (2022, EJOR 版 DOI 10.1016/j.ejor.2022.07.011)](https://arxiv.org/abs/2201.07525)
- 優勝の手法は Mikkelsen & Holm による「並列化した matheuristic」として Journal of Scheduling (2022) に載った。同誌の別論文は、グラフに基づく MIP 定式化を ITC 2019 の新しい最良の定式化として出している。
  - 出典: 検索結果の要約だけ。本文 (Springer・DTU orbit) は開けなかった — [J. Sched. 10.1007/s10951-021-00715-5](https://link.springer.com/article/10.1007/s10951-021-00715-5)、[DTU orbit (並列 matheuristic)](https://orbit.dtu.dk/en/publications/a-parallelized-matheuristic-for-the-international-timetabling-com/)
- XHSTT (高校の時間割。highschool1-aigio はこの形式から作った問題):
  - ITC 2011 は metaheuristic が優勢だった。
  - その後は IP (Kristiansen ほか 2015、Fonseca ほか 2017、Dorneles ほか 2017)、MaxSAT (Demirović & Musliu 2017、「MaxSAT-based large neighborhood search」)、CP (Demirović & Stuckey 2018、スケジューリング型の模型) が「とても効く」とされる。
  - XHSTT では IP の技法を時間制限なしで使うのが慣例になった。
  - 出典: [Ceschia ほか arXiv 2201.07525](https://arxiv.org/abs/2201.07525)
- Fonseca, Santos, Carrano, Stidsen (EJOR 262(1), 2017) "Integer programming techniques for educational timetabling" (highschool1-aigio の文献):
  - XHSTT の IP 定式化に新しいカットと再定式化を足し、LP 緩和のギャップを平均 32% 縮めた。
  - matheuristic の中で使い、11 問の最良解を更新した。
  - 出典: 検索結果の要約。PDF は開けず — [MIPLIB highschool1-aigio](https://miplib.zib.de/instance_details_highschool1-aigio.html)、[DTU orbit](https://orbit.dtu.dk/en/publications/integer-programming-techniques-for-educational-timetabling/)
- Dorneles, de Araújo, Buriol (C&OR 2014) "A fix-and-optimize heuristic for the high school timetabling problem":
  - MIP 模型に fix-and-optimize と VND を組み合わせた。
  - 分解は「クラス」「教員」「日」の 3 種類。
  - 7 問で新しい最良解を出し、うち 3 問は最適。
  - 出典: 検索結果の要約 — [KU Leuven の書誌](https://watt.cs.kuleuven.be/node/644)
- 大学の時間割では Lindahl, Sørensen, Stidsen の "A fix-and-optimize matheuristic for university timetabling" (J. Sched.) もある — [Ceschia ほか の参考文献](https://arxiv.org/abs/2201.07525)

**B. 勤務表 (nurse rostering)**
- nursesched-medium-hint03 は INRC 2010 の問題。文献は Santos, Toffolo, Gomes, Ribas, "Integer programming techniques for the nurse rostering problem", Annals of OR 239(1), 2016 — [MIPLIB](https://miplib.zib.de/instance_details_nursesched-medium-hint03.html)。
  - キーワードは cutting planes・MIP heuristics。近傍の定義と数値は本文が開けず未確認 — [IDEAS](https://ideas.repec.org/a/spr/annopr/v239y2016i1d10.1007_s10479-014-1594-6.html)
- INRC-II (2015〜) は多段 (週ごと) の問題。
  - 15 件の応募、7 件が決勝。結果は Ceschia ほか (Annals of OR 2019)。
  - 1 期間の IP 法はそのまま移せない、と書かれている — [INRC-II の規則 arXiv 1501.04177](https://arxiv.org/abs/1501.04177)、[Ann. OR 10.1007/s10479-018-2816-0](https://link.springer.com/article/10.1007/s10479-018-2816-0) (検索の要約)。優勝者と手法は確かめられなかった (Gaps)。

**C. 累積資源の推論 (RCPSP・job-shop)**
- Sidorov, "On inferring cumulative constraints", arXiv 2602.15635 (2026-02、査読前) — [arXiv](https://arxiv.org/html/2602.15635v1)
  - 手法: Cumulative を占有ベクトル上の線形不等式とみなす。cover を列挙し (上位 100 本)、Padberg 型の lifting (部分問題は Gurobi 12) をかけ、上位 5 本を新しい Cumulative として CP 模型に足す (根の前処理)。
  - 評価: RCPSP 736 問と RCPSP/max 349 問、Pumpkin (LCG) と CP-SAT、1 時間。
  - 双対の積分の比 (基準 / lifting、大きいほど lifting が良い):
    - RCPSP: 中央値 1.00、5 パーセンタイル 0.09、95 パーセンタイル 2.07。
    - RCPSP/max: 中央値 1.03、5 パーセンタイル 0.02、95 パーセンタイル 1.98。
  - 最適までの時間は大きく縮む例がある (数十分 → 1 秒未満)。
  - 新しい下界 25、上界 5、探索なしで直接得た下界 8。
  - **primal integral は一貫しては良くならず、悪くなる場合もある**。
  - 容量 1 (disjunctive) で最も効く。
  - 入力は CP 模型で、平らな MIP から検出するものではない。関連の仕事として SCIP の knapsack の lifting と CP-SAT の scheduling cuts を挙げる。
- CP-SAT は区間変数・NoOverlap・Cumulative・NoOverlap2D を持ち、LP の初期の行に scheduling relaxation を入れる。LP は各ノードで数反復だけ回す — [Perron, Didier, Gay, Davies の講演資料 (Scheduling Seminar)](https://schedseminar.github.io/presentations/SchedulingSeminar_LaurentPerron.pdf)
- OR-Tools には cumulative と no-overlap 用のカット生成の部品 (scheduling_cuts) がある — [OR-Tools reference](https://developers.google.com/optimization/reference/sat/scheduling_cuts)。カットの種類の詳細は未確認。
- Ku & Beck, "Mixed Integer Programming Models for Job Shop Scheduling: A Computational Analysis", C&OR 73 (2016) 165–173 — [econbiz](https://www.econbiz.de/Record/mixed-integer-programming-models-for-job-shop-scheduling-a-computational-analysis-wen-yang/10011502687)
  - job-shop の 4 つの MIP 定式化 (CPLEX・Gurobi・SCIP) を CP と比べ、CP が MIP より強いと引用される。
  - 本文は開けず、引用元の要約だけ。

**D. 汎用の構造駆動ヒューリスティクス**
- Gamrath, Berthold, Heinz, Winkler, "Structure-driven fix-and-propagate heuristics for mixed integer programming", Math. Prog. Comp. 11(4) 675–702 (2019、ZIB Report 17-56) — [Optimization Online](https://optimization-online.org/2019/03/7129/)
  - 変数を固定する順を、ソルバの大域構造 (clique 表・含意グラフ・変数の束) から「後の伝播への影響の予測」で決め、固定と伝播をくり返す。
  - 固定が十分なら LP、だめならサブ MIP を解く。LP 解も既知の解もいらないので、求解の最初に回せる。
  - 約 5 問に 3 問で解を見つけ、primal integral と平均時間を改善した (要旨)。

### Inferences
技法ごとの評価 (有望さは ENOMOTO の「最初の解」の弱点に対して):

| 技法 | 何か | なぜ効くか | 汎用 MIP での検出 | 汎用化の前例 | ENOMOTO での有望さ |
|---|---|---|---|---|---|
| fix-and-optimize (添字ごとの分解、ITC 2019 の優勝・Dorneles 2014) | 解の大部分を固定し、1 つの「クラス」「教員」「日」に属す変数だけを自由にしたサブ MIP を順に解く | 時間割では制約が添字ごとに局所的で、1 つの塊の中ならサブ MIP が速く解ける。分解の軸を替えると局所最適から抜ける | 列を、どの set-partitioning (= 1) 行に入るか (= 授業・看護師) と、どの set-packing 行に入るか (= 時刻・部屋の衝突) で塊に分ける。`analysis/alldiff_20261201` の 2 色の塗り分けと同じ型。名前のない MPS でも行の型から作れる | 汎用の「graph / constraint 近傍」(CP-SAT の LNS) が近い。ENOMOTO の ALNS-CP の graph 近傍 (既出 `analysis/alns_20261126/README.md`) は変数のつながりで選ぶだけで、「行の塊ごと」の分解ではない | **高** (ただし改善の側。最初の解は下の「違反を許す」形と組むときだけ) |
| 違反を許す fix-and-optimize (罰金つきの緩和から始める) | 硬い制約に違反変数を足して必ず実行可能な問題にし、LNS で違反を 0 に近づける | 時間割の競技会は「硬い制約の違反数 + 柔らかい制約」の 2 段の目的で回すのが普通。始めから実行可能解がある | set-partitioning・packing の行に違反変数を足すだけで汎用 (feasibility pump / 0 目的の段と同じ考え) | ENOMOTO の FJ・Local-MIP がこれに近い (違反の重みつきの局所探索) | **高** (FJ の終わりの「違反の少ない割り当て」を LNS の出発点に渡す形) |
| 累積の伝播 (time-table・edge-finding・energetic reasoning) | 資源の容量と作業の時間窓から開始時刻の範囲を狭める | 線形の行を 1 本ずつ伝播するより強く、矛盾を早く見つける | 時間添字の 0-1 変数 x[j,t] (Σ_t x[j,t] = 1) と、Σ_j Σ_{s∈(t−p_j,t]} r_j x[j,s] ≤ C (各 t) の行の族を探す | 前例は見つからない (CP-SAT・SCIP の cumulative は利用者が渡す模型。Sidorov 2026 も CP 模型が入力) | **低〜中** (gfd-schedule は MiniZinc の線形化なので構造が残っている可能性。ほかの 5 問は時間割・勤務表で、累積資源の型ではない) |
| 累積の cover + lifting (Sidorov 2026) | 累積を knapsack とみなして lifted cover を足す | 双対の限界を上げる | 上と同じ。中身は MIP の lifted cover と同じ | MIP 側の knapsack cover の lifting は既に普通 | **低** (primal に効かないと本人が報告) |
| structure-driven fix-and-propagate (Gamrath ほか 2019) | clique 表・含意グラフに沿って固定と伝播をくり返す | 時間割の「1 授業 1 時刻」構造に沿って固定すると伝播が連鎖する | もとから汎用 | SCIP に実装 (MPC 2019) | **中** (ENOMOTO にある fix-and-propagate・LCG との重なりを確かめる必要がある) |
| 列生成・パターン (シフトパターン) | 1 人分の勤務列を列にする DW | 柔らかい制約を列の中に閉じ込めると LP が強い | DW 検出 (GCG 型)。既出の `research_notes/MIP高速化の最新論文/parallel_conflict_sym_decomp.md` の [13] (RCPSP では B&P はほとんど効かない) | GCG | **低** (実装が大きく、最初の解の弱点には遠い) |

- 時間割で最良を持つのは「MIP ソルバ + 問題の添字に沿った大近傍」で、中身は汎用の LNS とほぼ同じ。違うのは近傍の切り方 (「1 クラス分」「1 日分」) だけである。行の型から自動で作れる見込みが高い。

### Gaps
- Mikkelsen & Holm (J. Sched. 2022) の近傍の具体的な定義・並列化・使った MIP ソルバと時間 (本文に届かず)。
- Fonseca ほか (EJOR 2017) のカットの中身 (clique・odd-hole など) と matheuristic の近傍。Santos ほか (Ann. OR 2016) の数値。
- INRC-II の優勝者と手法 (検索で出なかった)。
- Ku & Beck (2016) の表の数値。CP-SAT・CP Optimizer の scheduling cuts の具体的な種類。

## 問い 2: 平らな MIP から構造を自動で見つけて、これらを起動できるか。前例はあるか

### Takeaway
**平らな MIP の行から累積・disjunctive の制約を復元して CP の伝播をかける、という前例は見つからなかった。** 近い前例は次の 3 つ。
- 構造を汎用に使うヒューリスティクス (Gamrath ほか 2019)。
- CP 模型の中で累積を推論する仕事 (Sidorov 2026)。
- 平らな模型から意味のある変数・行の群を取り戻す partition refinement の仕事 (Salvagnin)。

一方、時間割・勤務表の MIPLIB の問題は、行の型 (set partitioning・packing・cardinality・invariant knapsack が多い) から分解の軸を作れる形をしている。

### Cited Findings
- 「平らな線形の行の並びから組合せの部分構造を取り戻すのは MIP の実装の標準になっている」と書き、partition refinement で変数と行の意味の群を復元する論文がある (Salvagnin、"detgroup") — [PDF](https://www.dei.unipd.it/~salvagni/pdf/detgroup.pdf) (検索結果の要約。本文は読んでいない)
- 多品種流の構造を MIP の行列から見つけてカットを作る McF separator (SCIP) は、同じ「構造の検出」の考えを別の構造に使った前例 — [Optimization Online の提出版](https://opus4.kobv.de/opus4-matheon/files/669/6792_20091129-submission-Optimization-Online.pdf)
- CUMULATIVE を MIP で書く普通の形は、時間添字の定式化と disjunctive の順序変数。検出するにはこの形を見分けることになる — [Agentic MIP Research, arXiv 2605.09186](https://arxiv.org/pdf/2605.09186) (検索結果の要約)
- Sidorov 2026 は入力が CP 模型で、平らな線形の模型からの検出は扱わない — [arXiv 2602.15635](https://arxiv.org/html/2602.15635v1)
- gfd-schedulen180f7d50m30k18 は「MiniZinc Challenge 2012〜2016 の CP 模型を線形化したもの」 — [MIPLIB](https://miplib.zib.de/instance_details_gfd-schedulen180f7d50m30k18.html)
  - MPS は Gurobi 7.0.2 と MiniZinc の開発版で作られた。
  - 文献は Belov, Stuckey, Tack, Wallace "Improved Linearization of Constraint Programming Models" (CP 2016)。
  - 行の型: precedence 102,946・general linear 152,628・cardinality 33,060。
  - COPT 7.0 が 12 スレッドで 30 分以内に解いた。
- MIPLIB の行の型 (元の問題) — 各問題の頁から:
  - highschool1-aigio: 92,568 行・320,404 列 (0-1 319,686)。set partitioning 17,329・equation knapsack 18,620・variable bound 19,870・cardinality 9,153・set packing 9,291。最良の既知解は「なし」 — [MIPLIB](https://miplib.zib.de/instance_details_highschool1-aigio.html)
  - physiciansched3-3: 266,227 行・79,555 列 (0-1 72,141・連続 7,414)。precedence 49,791・variable bound 158,326・bin packing 9,228・invariant knapsack 11,818。最良 2,623,271。文献なし — [MIPLIB](https://miplib.zib.de/instance_details_physiciansched3-3.html)
  - triptim1: 15,706 行・30,055 列 (0-1 20,456・一般整数 9,592)。非零 515,436。general linear 9,590・set covering 4,038・set packing 2,049。最良 22.8681。文献なし — [MIPLIB](https://miplib.zib.de/instance_details_triptim1.html)
  - nursesched-medium-hint03: 14,062 行・34,248 列。set partitioning 1,688・set packing 4,230・invariant knapsack 5,430。最良 115、難易度 hard — [MIPLIB](https://miplib.zib.de/instance_details_nursesched-medium-hint03.html)
  - academictimetablesmall: 23,294 行・28,926 列 (全部 0-1)。mixed binary 7,665・set covering 3,630・set packing 1,455。最良 0。文献は Friedman arXiv 1612.08777 — [MIPLIB](https://miplib.zib.de/instance_details_academictimetablesmall.html)
- **既出 (リポジトリ内の当方の計測)**: `analysis/cpsat_20261202/summ.txt` (CP-SAT に同じ MPS を渡す。CP の模型は渡していない。60 秒)
  - 4 スレッド:
    - academictimetablesmall: 当方は解なし、CP-SAT は 4.5 秒で最初の解、主ギャップ 0。
    - highschool1-aigio: 当方は解なし、CP-SAT は 10.3 秒で最初の解。
    - gfd-schedule: 当方は解なし、CP-SAT は 55.7 秒で最初の解、主ギャップ 0。
    - nursesched-medium-hint03: ギャップ 0.9945 対 0.8788、最初の解は 24.2 秒対 9.2 秒。
    - triptim1: 両方とも解なし。
  - 1 スレッド: highschool1-aigio は CP-SAT が 20.8 秒、academictimetablesmall と gfd は CP-SAT も解なし。
  - 同じ README で、academictimetablesmall の 4 スレッドは DLSTRICT が既定のときに解なしになる後退も記録されている (`analysis/cpsat_20261202/README.md` §6)。
- 既出: 割り当ての格子 (行の和 = 1・列の和 = 1) を見つける検出器と、Régin のマッチングの伝播を `analysis/alldiff_20261201/README.md` で試した。根でも木でも、行の伝播を超える固定がほぼなく閉じた。
- 既出: CP-SAT 型の ALNS (rins・random・graph の近傍と、難しさの自動の調整) は `analysis/alns_20261126/README.md` で既定になった。ただし暫定解のある問題でしか呼ばれない。
- 既出: Gurobi も 10 分で highschool1-aigio の暫定解を見つけられなかったという報告 (MIP 2022) が `research_notes/MIP高速化の最新論文/primal_heuristics.md` にある (検索結果の要約)。

### Inferences
- **CP-SAT は MPS だけ (累積・区間の大域制約なし) で highschool1-aigio・academictimetablesmall・gfd に解を出している。** だから CP-SAT の差は「スケジューリングの大域制約」ではなく、汎用の部品から来ている。候補は次のとおり。
  - 0-1 の行の SAT 型の扱い (at_most_one・exactly_one の検出と CDCL)。
  - violation LS / feasibility jump の多様な worker。
  - 解なしからでも回る LNS (CP-SAT には、解がない間に違反を減らす LNS の worker がある、という理解。ソースでは未確認)。
  - 4 スレッドで効き、1 スレッドでは academictimetablesmall・gfd に解がないので、**worker の多様さ (ポートフォリオ)** が主因と読める。
- 累積の検出は、対象 6 問のうち gfd-schedule だけに当てはまりうる。MiniZinc の線形化 (Belov ほか 2016) は、整数変数の値を 0-1 で表す encoding (x = Σ v·y_v、Σ y_v = 1) と、大域制約の分解の行を残す。だから次の 2 つを LCG に渡すほうが、累積の検出より広く効く (推論。gfd の行を数えて確かめる必要がある)。
  - 「整数変数 = 0-1 の値 encoding」の検出 (LCG の領域の表現にそのまま対応する)。
  - precedence 行 (x_i + d ≤ x_j) の差分の制約グラフ。
- 時間割・勤務表の 4 問 (highschool1・academictimetable・nursesched・physiciansched) は、set partitioning (= 1 授業 1 時刻、1 人 1 日 1 シフト) と set packing・cardinality (衝突・上限) が主。次の手順で、名前なしで「添字ごとの塊」が作れる。
  1. = 1 の行を「事象」とする。
  2. 事象の列が共有する packing 行を「資源・時刻」とする。
  3. 列を (事象, 資源) の 2 部の構造に分ける。
- **最初の解の段に効く汎用化の形は、構造を検出して伝播を強めることではない。「違反を許す出発点 + 行の塊に沿った LNS (サブ MIP か FJ)」である。** alldiff の試行 (伝播の追加はほぼ効かなかった) もこれと合う。

### Gaps
- CP-SAT の presolve が、線形の行から区間・no_overlap・cumulative を復元するかどうか (ソースを読んでいない。見た資料では確かめられない)。
- Gurobi・CPLEX・COPT に、平らな MIP から時間割・スケジューリングの構造を検出する機能があるか (公開の資料は見つからない)。
- triptim1 (一般整数 9,592・general linear 9,590) の中身。文献がなく、列車の時刻表の何の定式化か (PESP 型か) は分からない。
- physiciansched3-3 の定式化 (提出者 Pelin Damci-Kurt、文献なし)。

## 問い 3: 名前の挙がった問題で、ENOMOTO の最初の解に最も効きそうなものは

### Takeaway
優先度の順は次のとおり (根拠は上の 2 問と既出の計測)。
1. **解のない段でも回る、行の塊 (事象・資源・日) に沿った LNS**。FJ・Local-MIP の違反の少ない割り当てを出発点にし、違反を目的にしたサブ MIP で直す。ITC 2019・XHSTT の fix-and-optimize の汎用版にあたる。
2. **4 スレッドの worker の多様化** (CP-SAT との差の主因らしい)。
3. gfd-schedule に限り、MiniZinc の線形化の構造 (値の encoding・precedence) を LCG に渡すこと。

累積の edge-finding・energetic reasoning・cover lifting と、シフトパターンの列生成は、最初の解には優先度が低い。

### Cited Findings
- ITC 2019 の優勝と 2 位はどちらも MIP を使った手法で、優勝は fix-and-optimize — [Ceschia ほか arXiv 2201.07525](https://arxiv.org/abs/2201.07525)
- XHSTT の fix-and-optimize は、クラス・教員・日の 3 種の分解を VND で切り替える — [Dorneles ほか (書誌)](https://watt.cs.kuleuven.be/node/644)
- 累積の lifting は双対側に効き、primal integral は一貫しては良くならない — [Sidorov arXiv 2602.15635](https://arxiv.org/html/2602.15635v1)
- structure-driven fix-and-propagate は LP 解も既知の解もなしに回り、約 6 割の問題で解を見つける — [Gamrath ほか MPC 2019](https://optimization-online.org/2019/03/7129/)
- 既出: CP-SAT は MPS だけで academictimetablesmall (4.5 秒)・highschool1-aigio (10.3 秒)・gfd (55.7 秒) に 4 スレッドで解を出し、当方は 60 秒で解なし (`analysis/cpsat_20261202/summ.txt`)
- 既出: CP-SAT の強みは 4 スレッドの worker の多様さ (LNS の種類・FJ・CDCL・LP あり / なし) と読む分析がある (`analysis/cpsat_20261202/README.md` 読み取り 1)

### Inferences
問題ごとの見立て (推論。どれも試していない):

| 問題 | 構造 (MIPLIB の行の型) | 効きそうな手 |
|---|---|---|
| highschool1-aigio | 時間割 (XHSTT)、0-1 が 32 万、set partitioning・equation knapsack・cardinality | 事象 (授業) × 時刻の塊の LNS。違反を許して始める。CP-SAT が MPS だけで 10 秒 (4T) なので、FJ・Local-MIP の worker 構成の見直しも効く見込み |
| academictimetablesmall | 時間割 (Friedman)、全部 0-1、mixed binary 7,665 | CP-SAT が 4.5 秒で最適。まず DLSTRICT の後退 (既出) を除き、次に worker の多様化 |
| nursesched-medium-hint03 | INRC 2010、set partitioning・packing・invariant knapsack | 看護師ごと・日ごとの塊の LNS (改善の側)。最初の解は出ているので、ALNS-CP に「看護師の行の塊」の近傍を足す |
| physiciansched3-3 | precedence 49,791・variable bound 158,326・bin packing | 連続変数があり (7,414)、mixed。行の塊 LNS の候補だが、大きさから見てサブ MIP の時間が要る |
| gfd-schedule | MiniZinc の CP の線形化 | 値の encoding と precedence を LCG に。CP-SAT は 4T で 55.7 秒、COPT は 12 スレッドで 30 分以内 (MIPLIB) で、どちらも重い |
| triptim1 | 一般整数 9,592・非零 51 万の密な行 | CP-SAT も解なし。手がかりが少なく、優先度は低い |

- 実装の順の案:
  1. 行の型で「事象 (= 1 の行)」と「資源 (packing・cardinality の行)」を塗り分ける (`alldiff.rs` の detect を流用)。
  2. FJ・Local-MIP の終わりの割り当てから、違反の行を含む塊を自由にし、違反変数つきのサブ MIP (目的 = 違反の和) を解く。
  3. ALNS-CP の腕に「塊」近傍を足し、解がない間も呼ぶ。
- 手間: 1〜3 は中 (既存の ALNS-CP・サブ MIP・alldiff の検出の上に乗る)。累積の検出と伝播は大で、当てはまる問題が少ない。

### Gaps
- 「違反を許す LNS」を汎用 MIP ソルバに入れて、時間割の MIPLIB の問題で最初の解を出したという計算の報告は見つからなかった (CP-SAT の該当の worker の中身も未確認)。
- highschool1-aigio に実行可能解を出した報告 (MIPLIB 上は「解なし」のまま)。XHSTT 形式のままなら GOAL・KHE などの専用ソルバが解を持つはずだが、MIP の問題と対応づけた資料は見ていない。
