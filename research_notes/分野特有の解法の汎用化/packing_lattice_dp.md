# 分野特有の解法 (詰め込み・格子・DP・グラフ) の汎用 MIP への持ち込み

調べた日: 2026-12-11。外部サイトのうち link.springer.com・www.cmu.edu・research.dial.uclouvain.be はこのセッションのネットワークで名前解決できず、本文を読めなかった (検索の要約だけ使い、数字は本文で確かめていない印 (△) を付けた)。
リポジトリの既存の記録と重なるものは「既出」とし、ファイルを示した。

## 1. どの分野特有の技法が、その分野で大きく効くか (根拠つき)

### Takeaway
格子基底簡約 (AHL の核の書き直し・格子列挙) は market split / 等式ナップサックで桁違いに効く (ノード 2〜3 桁減、MIPLIB の markshare2 が 600 秒切れ → 5.5 秒の報告あり)。arc-flow・DP 型の擬多項式定式化は bin packing・cutting stock で最先端。DD (決定図) の緩和・制限は独立集合などで強い限界を出す。いずれも「構造が当たれば大きい、当たる問題は少ない」型。

### Cited Findings

**(a) 格子基底簡約: Aardal–Hurkens–Lenstra (AHL) の核の書き直し・Krishnamoorthy–Pataki の値域の書き直し**
- 何か: 等式 Ax = d (x 整数) の解を x = x_d + Qλ (Q は A の整数の核の基底を LLL で簡約したもの、λ は整数) と書き直し、λ の空間で分枝する。簡約で Q の列が短く直交に近くなり、λ で分枝すると「薄い方向」で分枝したことになる。値域の書き直し (Krishnamoorthy–Pataki) は制約行列の列そのものを単模行列で簡約基底にする。両者の区別 — [Aardal ら, Lattice reformulation cuts (検索の要約)](https://research.dial.uclouvain.be/server/api/core/bitstreams/df251efc-157b-48d4-b344-fcd4b87fe82c/content) (△ 本文未読)
- なぜ効くか: market split の LP 緩和は分数解を大量に持ち、0-1 の 1 変数分枝では分枝木が指数的に大きい。簡約後は λ の各成分の取りうる幅が小さく、分枝の深さ・幅が減る。Pataki らは「簡約して得た短く直交に近い列の行列をそのまま IP ソルバーに渡す」前処理の見方で、ランダムな等式ナップサックでの分枝限定の複雑さを解析した — [Pataki, Tural, Wong: Basis Reduction, and the Complexity of Branch-and-Bound (arXiv 0907.2639, SODA 2010)](https://arxiv.org/pdf/0907.2639)
- 歴史: Aardal, Bixby, Hurkens, Lenstra, Smeltink (IPCO 1999) が Cornuéjols–Dawande の market split に LLL を使った — [ResearchGate の書誌](https://www.researchgate.net/publication/221316877_Market_Split_and_Basis_Reduction_Towards_a_Solution_of_the_Cornuejols-Dawande_Instances)。Wassermann (J. Comb. Optim. 2002) は格子点の列挙 (Schnorr–Euchner 型) で解いた — [Springer 書誌](https://link.springer.com/article/10.1023/A:1013355015853)
- 最新の数字: Wassermann (arXiv 2508.08702, 2025 投稿・2026 改訂) の solvediophant は QOBLIB の market split を m = 14 まで普通の計算機で解く。通常の branch-and-cut は m = 7 程度、GPU の Schroeppel–Shamir は m = 11 まで — [arXiv 2508.08702](https://arxiv.org/abs/2508.08702)、[GPU Schroeppel–Shamir (arXiv 2507.05045)](https://arxiv.org/pdf/2507.05045)。ただしこれは実行可能性 (解を 1 つ見つける) で、markshare の「スラック和の最小化」ではない。
- **既出**: AHL の書き直しは当リポジトリで Python 版・Rust 版の試作がある。Python 版 (120 秒・4T) でスラックを除いた markshare_5_0 が「120 秒・1100 万ノードで終わらない → 16.2 秒・3 万ノード」、markshare1 (6×50) が「終わらない → 58.4 秒で実行不能」 — analysis/hnfpre_20261107.md §6。Rust 版 `ENOMOTO_MIP_HNFPRE_LAT` (src/mip/hnflat.rs、既定オフ) は MIPLIB の markshare_4_0 を 1.9 → 0.5〜0.9 秒、markshare_5_0 を 169〜181 → 54〜66 秒にしたが、markshare1・markshare2 (最適化版) は 300 秒切れのまま、pk1 は 15 秒 → 300 秒切れに悪化 — analysis/hnfpre_20261107.md §9.2–9.3。Hermite 標準形の合同式による前処理 (HNFPRE) は既定 `full` — analysis/hnffull_20261208/README.md。

**(b) 汎用ソルバーへの格子書き直しの持ち込み (最近の例)**
- HiGHS の issue #3887 (2026-12): 「純整数の等式系」に限って、前処理の最後に x = x0 + Qλ (Q は LLL の後 BKZ で簡約) へ書き直し、λ 空間で箱を囲む楕円体の中の整数点を「目的値の水準ごとに」列挙する。markshare のスラック列 (±1 の係数 1 つ・同じ正の費用・下限有限) は「各目的値 k でスラックの和を固定し、その分け方を列挙」で扱う。区間演算 (LDLᵀ の外向き丸め) と誤差上界付きの倍精度探索で、証明できない部分からは結論を出さない — [HiGHS issue #3887](https://github.com/ERGO-Code/HiGHS/issues/3887)
- 同 issue の数字 (Mittelmann の設定、1 スレッド、600 秒): markshare2 は時間切れ → 5.53 秒で最適、markshare_4_0 は 252 秒 → 0.01 秒。Mittelmann の全体で解けた数 99 → 100、SGM 比 0.969 (markshare 2 問を除くと 0.998)。ほかの 238 問は入口の条件で外れ、状態は変わらない — [HiGHS issue #3887](https://github.com/ERGO-Code/HiGHS/issues/3887)
- 同 issue の検証: 小さい market split 24,000 回で総当たりと比べ誤答 0。探索半径を相対 1e-9 削った壊した版では 300 回中 82 回誤答 — 数値の安全性が要であることを示す。実装は C++ 約 1,800 行 (うち約 900 行が markshare 型専用)、保守担当は「まれな問題にこの量のコードが見合うか」と疑問を出している (採用は未定) — [HiGHS issue #3887](https://github.com/ERGO-Code/HiGHS/issues/3887)
- 混合整数への一般化: Aardal・Lodi らの「lattice reformulation cuts」は、格子の書き直しから元の空間のカットを作り、MIPLIB 3.0 の混合整数 43 問で整数ギャップの平均約 24%、純整数 24 問で約 72% を閉じたと要約されている — [Aardal ら (検索の要約)](https://research.dial.uclouvain.be/server/api/core/bitstreams/df251efc-157b-48d4-b344-fcd4b87fe82c/content) (△ 本文未読。年・掲載誌・比べた相手 (GMI など)・時間の負担は確かめられていない)

**(c) arc-flow・擬多項式定式化 (bin packing・cutting stock・knapsack)**
- 何か: 容量 W のナップサックを「0〜W の容量の点を節点、品目を置くことを弧」とするネットワークの流れで書く (Valério de Carvalho 1999)。LP 緩和は Gilmore–Gomory の列生成の定式化と同じ強さで、列生成なしで汎用ソルバーに渡せる。Vance の Dantzig–Wolfe も幅が同じなら Gilmore–Gomory と同値 — [Brandão & Pedroso, General Arc-flow Formulation with Graph Compression (arXiv 1310.6887)](https://arxiv.org/abs/1310.6887)
- 効き目: Brandão–Pedroso は多次元のベクトル詰め込みへ一般化し、グラフ圧縮で弧を減らす — [arXiv 1310.6887](https://arxiv.org/pdf/1310.6887)。Delorme・Iori の強化した擬多項式定式化は全問題で最先端、新しい最適証明も出したと要約されている — [de Lima ら 2021 の概説 (preprint)](https://iris.unimore.it/bitstream/11380/1251647/1/deLimaAlvesCalutiauxIoriValeriodeCAavalho2021-Preprint.pdf) (△ 数字は未確認)
- arc-flow と Dantzig–Wolfe の比べ (2026): 部分問題が低次元・緩い時は arc-flow、主問題が小さい時は DW が有利 — [arXiv 2602.22589 (検索の要約)](https://arxiv.org/pdf/2602.22589) (△)
- **既出なし** (analysis・docs に arc-flow・Valério de Carvalho の語は無い)。

**(d) DP によるナップサック行の伝播**
- 何か: 1 本のナップサック行の実行可能解を DP の層グラフ (重みの和を状態) で表し、どの経路にも乗らない値を消す (領域無矛盾)。Trick (Annals of OR 118, 2003) は「通常は単純な上下限の議論で扱うナップサック制約」に DP 構造を使い、試験例で分枝が大きく減ったと述べる — [IDEAS の書誌](https://ideas.repec.org/a/spr/annopr/v118y2003i1p73-8410.1023-a1021801522545.html)、[MaRDI の要約](https://portal.mardi4nfdi.de/wiki/Item:Q1861937)
- **既出**: HNFPRE の合同式 (gcd・法による丸め) は、DP 伝播のうち「係数の公約数から来る穴」を拾う部分に当たる — analysis/hnfpre_20261107.md。行ごとの DP 伝播そのものは記録に無い。

**(e) 決定図 (DD)**
- Becker, Behle, Eisenbrand, Wimmer (WEA 2005, LNCS 3503): 0-1 IP の制約から BDD を作り、そこから妥当不等式を作るカット生成器を branch-and-cut に組み込み、MAX-ONES と乱数の 0-1 IP で試した。Behle の博士論文 (2007) も同じ — [EPFL の PDF](https://infoscience.epfl.ch/record/121629/files/BDD.pdf?version=1)、[Behle 論文](https://www.mpi-inf.mpg.de/~behle/publications/behle_thesis.pdf) (△ 本文未読)
- Tjandraatmadja & van Hoeve (Math. Prog. Comp. 13(2):225–256, 2021) "Incorporating bounds from decision diagrams into integer programming": 適した部分構造があれば機会的に DD を作り、整数計画ソルバーの「衝突グラフ (conflict graph)」が DD に向くことを示す — [Springer](https://link.springer.com/article/10.1007/s12532-020-00191-6)。van Hoeve の解説 (INFORMS TutORial 2024) は「調べた MIP のモデルで計算上の利益が強かった」とする — [TutORial PDF](https://optimization-online.org/wp-content/uploads/2024/09/DD_TutORial_2024.pdf) (△ 具体の数字は本文が読めず未確認)
- Tjandraatmadja の博士論文 (CMU 2018) "Decision Diagram Relaxations for Integer Programming" に、分枝限定での DD の限界・target cuts の章がある — [CMU](https://www.cmu.edu/tepper/programs/phd/program/assets/dissertations/2018-operations-research-tjandraatmadja-dissertation.pdf) (△ 未読)
- **既出**: DD の語は analysis/neos-2978193-inde_tree_20261020.md に出るのみ (DD を MIP に入れた試作の記録は無い)。

**(f) グラフ彩色・最大クリーク**
- **既出**: chromaticindex512-7 は「LP の下界は 3 のまま、最適 4 の証明は探索だけで決まる」。端の部品 (12 節点・18 辺・72 列) だけで 3 色では塗れず、CP-SAT は 3.5〜5 秒、Exact は 3.8 秒、ENOMOTO 既定は 191〜373 秒 — analysis/deep_chromatic_20261203/README.md §1–2。クリークの表の扱いは analysis/survey_20261202/README.md (HiGHS PR #3312・PaPILO のクリーク併合)。
- 彩色の B&B (DSATUR 系)・最大クリークの B&B (MaxSAT 推論の上界) の文献の数字は、この調査では取りにいけなかった (Gaps)。

**(g) ロットサイズ**
- **既出**: (l,S) 不等式・mixing の検出と分離 (DP で O(T²)) は analysis/cutsurvey_20261204/README.md の案 4 (Pochet & Wolsey 2006 ほか)。ここでは新しい情報を足していない。

**(h) peg solitaire**
- Kiyomi & Matsui (Computers and Games 2000, LNCS 2063): peg solitaire を IP として扱い、Berlekamp の pagoda 関数 (実行不能を示す道具、Conway・Guy は LP で求めた) と結びつけ、IP による枝刈りと後戻り探索を組み合わせた。IP が大きく市販ソフトでは直接解きにくいとも述べる — [researchr の書誌](https://researchr.org/publication/KiyomiM00)、[京大数理研講究録 1185](https://www.kurims.kyoto-u.ac.jp/~kyodo/kokyuroku/contents/pdf/1185-11.pdf) (△ 本文未読)

### Inferences
- 「その分野で桁違い」の根拠がそろっているのは格子 (market split) と arc-flow (bin packing・cutting stock)。DD は独立集合・集合被覆の型で強いが、MIP の中での数字はこの調査で確かめられていない。
- 格子は当リポジトリで既に効き目 (ノード 50〜100 分の 1) を確かめており、足りないのは「最適化版 (スラックつき) の扱い」と「解を見つける力」。HiGHS の issue の作り (目的値の水準ごとの列挙) はまさにこの穴を埋めている。

### Gaps
- Aardal–Lodi らの lattice reformulation cuts の年・掲載誌・時間の負担・比較相手は、PDF の置き場所に届かず確かめていない。
- Tjandraatmadja–van Hoeve 2021 の具体の数字 (速さ・ノード減・どの問題群か) は Springer・CMU に届かず未確認。
- 彩色・最大クリークの専用 B&B の最新の数字、Held–Cook–Sewell (MPC 2012) の安全な下界の数字は取りにいけなかった。
- GCG (自動 Dantzig–Wolfe) の MIPLIB での数字 (Bergner ら, Math. Prog. 2015) は検索で出ず、未確認。

## 2. 汎用化されたもの・汎用化できそうなもの (平の MIP での構造の自動検出、MIPLIB での根拠)

### Takeaway
格子の書き直しは「純整数・有限の箱・整数係数の等式」という簡単な判定で自動検出でき、汎用ソルバーに入れた例 (HiGHS の提案、当リポジトリの HNFPRE_LAT) がある。MIPLIB で当たるのは markshare 型だけ (Mittelmann 240 問中 2 問) だが当たれば桁違い。DD は衝突グラフから自動で作れることが示されている。arc-flow・DP 伝播はナップサック行の検出は簡単だが、MIPLIB での汎用の効き目の根拠は見つからなかった。

### Cited Findings
- 格子 (純整数の等式): HiGHS の入口条件は「前処理後に全列が整数・暗黙の整数・整数値に固定で、有限の箱、整数の費用、A x = d」。Mittelmann の 240 問中、当たるのは markshare2・markshare_4_0 だけで、ほか 238 問は入口で外れ状態は変わらない。連続列があると当たらない (Open Energy Benchmark の MILP は 1 問も当たらない) — [HiGHS issue #3887](https://github.com/ERGO-Code/HiGHS/issues/3887)
- 格子 (当リポジトリ、既出): `HNFPRE_LAT` の条件 (整数列 2〜120 本・有限の上下限・係数整数で 3 列以上の等式・連続列 2 本以上を含む等式なし) に合うのは 245 問のうち markshare_4_0・markshare_5_0・markshare1・markshare2・pk1 の 5 問 (pk1 は最後の条件で外す) — analysis/hnfpre_20261107.md §9.2。HNFPRE の合同式 (書き直しなし) は 58 問で 2 問・Mittelmann 186 問で 15 問・MIPLIB の実行不能 45 問で 8 問に当たる — 同 §結論。
- 混合整数への格子: lattice reformulation cuts は MIPLIB 3.0 の混合整数 43 問で平均約 24% のギャップを閉じたと要約 — [Aardal ら (検索の要約)](https://research.dial.uclouvain.be/server/api/core/bitstreams/df251efc-157b-48d4-b344-fcd4b87fe82c/content) (△)
- DD: Tjandraatmadja–van Hoeve 2021 は「部分構造があれば機会的に DD を作る」汎用の枠で、整数計画ソルバーが持つ衝突グラフを DD の材料にする — [Springer](https://link.springer.com/article/10.1007/s12532-020-00191-6)、[van Hoeve TutORial 2024](https://optimization-online.org/wp-content/uploads/2024/09/DD_TutORial_2024.pdf)
- DD のカット: Becker–Behle–Eisenbrand–Wimmer (2005) は 0-1 IP の汎用のカット生成器として作ったが、試した問題は MAX-ONES と乱数の 0-1 IP — [EPFL](https://infoscience.epfl.ch/record/121629/files/BDD.pdf?version=1) (△)
- arc-flow: 多制約版への一般化 (複数のナップサック制約) は Brandão–Pedroso にあるが、汎用 MIP の中で「ナップサック型ブロックを自動で arc-flow に書き直す」試みと MIPLIB の数字は、この調査では見つからなかった — [arXiv 1310.6887](https://arxiv.org/abs/1310.6887)
- 構造の検出の手がかり: MIPLIB の制約分類 (Bin Packing・Knapsack・Integer Knapsack・Set Partitioning など) は自動の行の型判定であり、例えば ns1952667 は 40 本すべてが Integer Knapsack と General Linear に分類され、類似の問題に markshare が挙がる — [MIPLIB ns1952667](https://miplib.zib.de/instance_details_ns1952667.html)

### Inferences
- 自動検出の容易さで並べると、(1) 純整数の等式系 (格子、判定はほぼ自明)、(2) 衝突グラフ上の独立集合型 (DD・クリーク、ENOMOTO は衝突グラフを既に持つ)、(3) 行ごとのナップサック (DP 伝播、係数の和が小さい行に限る)、(4) ブロック対角のナップサック (arc-flow / DW、ブロック検出が要る)、(5) ロットサイズの流れの行 (cutsurvey 案 4)。
- MIPLIB での「平均の」効き目を示す根拠は格子 (HiGHS: SGM 0.969、ほぼ markshare 2 問だけ) しかない。どれも「少数の問題で大きく効く、ほかは中立」型と見るのが妥当 (推測)。
- 格子の汎用化で一番危ないのは数値 (LLL・列挙の丸め)。HiGHS の壊した版の誤答 82/300 は、ENOMOTO が i128 の整数演算と U U⁻¹ = I の検査 (hnflat.rs) を持つことの重要さを裏付ける (推測)。

### Gaps
- DD を MIP に入れた汎用の試みの MIPLIB での数字は見つからなかった (Tjandraatmadja–van Hoeve の評価が MIPLIB か独立集合の型の生成問題かも未確認)。
- arc-flow / DP 伝播を汎用 MIP に自動で持ち込んだ例と数字は見つからなかった。

## 3. ENOMOTO の弱い問題 (等式ナップサック型・解が見つからない型) に一番効きそうなもの

### Takeaway
markshare2 には「格子の書き直し + 目的値の水準ごとの列挙」(HiGHS issue #3887 の作り) が最有力で、ENOMOTO の HNFPRE_LAT の足りない所 (スラックの扱い・解を見つける力) をそのまま埋める。mad・CMS750_4・neos-2657525-crna は連続列・不等式が混ざり純整数の格子に当たらないので、効くとしても lattice reformulation cuts の型 (根拠は弱い)。解が見つからない 3 問は格子より、構造に合わせた探索 (LCG・DP) の方が向く。ns1952667 は「整数ナップサック 40 行・一般整数 13264 列」で markshare に似るが、列が多すぎて全 LLL は重い。

### Cited Findings
- markshare2: HiGHS の書き直しで時間切れ (600 秒) → 5.53 秒、markshare_4_0 で 252 → 0.01 秒 — [HiGHS issue #3887](https://github.com/ERGO-Code/HiGHS/issues/3887)。ENOMOTO の HNFPRE_LAT は markshare2 で 300 秒切れ (暫定解 2 または 10512、下界 0) — analysis/hnfpre_20261107.md §9.3 (既出)。当リポジトリでは「スラックを入れると格子が自明になる。目的値 k ごとに Σ s = k の実行可能性を解くか、スラックも λ の空間に入れる工夫が要る」と既に書いている — 同 §6 (既出)。
- mad・markshare2・CMS750_4・neos-2657525-crna は 1 列の離接で上がる幅が 0.1% 未満、MIR 閉包・split 閉包でも 0%、HiGHS も動かない — analysis/cutsurvey_20261204/README.md §1.4・案 5 (既出)
- neos-2657525-crna: 524 列 (0-1 146・一般整数 378・連続 0)、342 行 (Integer Knapsack 15・General Linear 177・Aggregations 86・Set Partitioning 36 (前処理後))。最適 1.810748。似た問題に neos-2624317-amur・neos-2656603-coxs (実行不能) など — [MIPLIB neos-2657525-crna](https://miplib.zib.de/instance_details_neos-2657525-crna.html)。連続列は無いが、目的値 1.81 が整数でない点・等式か不等式かは本文から分からない。
- ns1952667: 一般整数 13,264 列・41 行・非ゼロ 335,643 (密度 0.62)、目的 0 (実行可能性)、40 行が Integer Knapsack / General Linear、ブロック 1 つ、似た問題に markshare 型 — [MIPLIB ns1952667](https://miplib.zib.de/instance_details_ns1952667.html)。ENOMOTO は 600 秒で解なし — analysis/biglp_20261121/README.md・analysis/mittelmann_ready_20261103/correct.md (既出)
- cryptanalysiskb128n5obj16: 0-1 47,830・一般整数 1,120・98,021 行、MiniZinc の CP モデルの線形化 (Belov ら 2016)。唯一の既知解は Gurobi 10.0.1・8 スレッドで約 7 時間 (2023)。兄弟の obj14 は実行不能 — [MIPLIB cryptanalysiskb128n5obj16](https://miplib.zib.de/instance_details_cryptanalysiskb128n5obj16.html)
- peg-solitaire-a3: 0-1 4,552 列・4,587 行、前処理後は Bin Packing 2,945・Cardinality 1,191 など。最適 1 — [MIPLIB peg-solitaire-a3](https://miplib.zib.de/instance_details_peg-solitaire-a3.html)。ENOMOTO は既定で 404 秒で解けた回がある (別の腕は時間切れ) — analysis/rootgap_20261121/README.md (既出)。peg solitaire には pagoda 関数による枝刈り (実行不能の証明) と後戻り探索の組み合わせの先行例がある — [Kiyomi & Matsui 2000](https://researchr.org/publication/KiyomiM00)
- chromaticindex: LP 下界は最後まで 3、証明は端の 72 列の部品で閉じる。CP-SAT 3.5〜5 秒 — analysis/deep_chromatic_20261203/README.md (既出)

### Inferences
- **一番の候補 (markshare2)**: HNFPRE_LAT に「スラック列の型 (±1 の係数 1 つ・同じ費用) を見つけ、目的値 k = 0, 1, 2, … の順に Σ s = k を固定した純整数の等式系を格子で解く」層を足す。k ごとの部分問題は ENOMOTO の B&B (λ 空間) で解いてもよいし、HiGHS のように楕円体の中の格子点列挙をしてもよい。HiGHS の数字 (5.5 秒) から、ENOMOTO の既定の 86% ギャップはほぼ確実に閉じる見込み (推測)。手間は中 (hnflat.rs が既にある)。誤答対策として、HiGHS の「証明できない部分から結論を出さない」規律と、戻した解の元問題での検査 (hnflat.rs に既にある) を保つ。
- **mad・CMS750_4**: 連続列 (偏差・スラック) を持つ型と見られ (要確認)、純整数の格子は当たらない。効くとしたら (1) 整数列だけの等式部分の格子で分枝の向きを作る (hyperplane branching の考え)、(2) lattice reformulation cuts。根拠が MIPLIB 3.0 の平均 (△) しかなく、優先度は中〜低 (推測)。
- **neos-2657525-crna**: 連続列 0・一般整数主体なので、行の向き (等式か) を確かめて HNFPRE_LAT の条件 (整数列 120 本以下) を広げられるか調べる価値がある。列 524 本は LLL の手間として十分小さい (推測)。似た問題 (amur・coxs・aoos・brda) をまとめて試せる。
- **ns1952667**: 「整数ナップサックの密な 40 行 × 一般整数 13,264 列・目的 0」は markshare 型の巨大版で、MIPLIB も markshare を類似とする。全列の LLL は n ≈ 1.3 万で重い (LLL は列数の多項式でも 3〜4 乗程度) ので、(1) 行が等式なら核の部分基底だけ作る・列を集約する、(2) 40 行の重みの和を状態とする DP / meet-in-the-middle で実行可能解を作るヒューリスティック、が候補。どちらも根拠となる先行例は見つからず推測。
- **cryptanalysiskb128n5obj16**: CP の線形化で、DP・格子の構造は見えない。LCG / SAT 側の強化 (CP-SAT・Gurobi に解かせ方を学ぶ) の方が筋 (推測)。この調査の範囲の技法は当たりにくい。
- **peg-solitaire-a3**: pagoda 関数は「到達できない局面の LP 双対による実行不能の証明」で、MIP では LP の双対が自然に出す。分野特有の利点は後戻り探索 + pagoda 枝刈りの組み合わせなので、LCG での探索に LP の双対 (reduced cost の枝刈り) を流す方向が近い (推測)。
- **chromaticindex**: DD・彩色 B&B より、すでに記録にある「小さな部品で閉じる証明」(部品の切り出し・LCG) の方が近道 (既出の結論の通り)。衝突グラフ上の DD 限界 (Tjandraatmadja–van Hoeve) は「辺彩色で LP=3 の壁」を破る力があるかは不明 (推測)。

### Gaps
- mad・CMS750_4・markshare2・crna・ns1952667 の行が等式か不等式か、連続列の有無を手元の MPS で確かめられなかった (このセッションには MPS が無かった)。ns1952667 の MIPLIB の分類は合計 81/40 行で表の数と食い違っている。
- ns1952667 を誰がどの方法で解いたかは MIPLIB に書かれていない。
- markshare2 の HiGHS の数字は issue の投稿者の報告で、第三者の再現はない (2026-12 時点で採用も未定)。
