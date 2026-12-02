# 最近の MIP ソルバー技術の調べ (2022〜2026、文献のみ・計測なし)

親 (HEAD5) の依頼「比較で参考になりそうなものの調べを全て始める」の 1 つ。公開の報告書・講演・論文から技術を拾い、当方にあるかを src・analysis・docs で突き合わせ、取り入れる順を付けた。

- 調べた日: 2026-12-02。突き合わせは ccr-1beed81b-ex0uhq の db6860509 以降の作業木で行った。
- ほかの子の受け持ちは除くか、名前だけにした。
  - CP-SAT: HJZ2・Gm3w・JJTM・HNG2・J4XT
  - cuOpt: Fnaw
  - Exact・RoundingSat: H7if
  - FJ と Local-MIP の中身: EwwjY
- 関連する既存の比較表もある。
  - `analysis/cuopt_20261202/README.md`: cuOpt との比較 (FJ・FP・丸め・LNS)
  - `analysis/hybrid_20261202/README.md`: CP-SAT との比較

## 0. 読めた資料と読めなかった資料

**読めたもの (全文)**
- SCIP 8.0・9.0・10.0 の Release Report (arXiv)
  - 2112.08872 (8.0)
  - 2402.17702 (9.0)
  - 2511.18580 (10.0)
- HiGHS の各タグの `FEATURES.md` (v1.8.0〜v1.16.0) と主な PR の説明。PR の数字は要約を通した引用なので、厳密な値は PR ページで確かめること。
- INFORMS「Recent Progress in Optimization Software」の各社講演 PDF (plato.asu.edu/ftp/informs_talks_2024〜2026/)
  - Gurobi: rothberg、steffy
  - Xpress: perregaard
  - COPT: gamrath、dahl
  - Optverse: zhou
  - MindOpt: huang
  - SCIP: gioni
- arXiv の論文 (下で個別に挙げる)。

**読めなかったもの (このセッションの網の許可外)**
- 各社のサイト: gurobi.com、fico.com、opt.aliyun.com
- 論文の出版社: sciencedirect、springer、dagstuhl、ijcai、jair
- HiGHS 関係: jump.dev の HiGHS Workshop スライド、ergo-code.github.io

これらは検索の要約か、後の論文での引用だけを根拠にした。その箇所には【要約】と付けた。数字はどれも各社・著者の自己申告で、テスト集合は各々違う。

## 1. 技術の一覧 (出典・中身・報告された効果・当方)

当方の欄の意味は次のとおり。
- 同等 / 弱い / 無い: 既定の状態で判定した。
- 試作 (既定 off): `ENOMOTO_*` で入るもの。
- 削除済み: 2026-11-18 の片付けで消えたもの。

### 1.1 分枝・ノード処理

| 技術 | 出典 | 中身 | 報告された効果 | 当方 |
|---|---|---|---|---|
| 分枝スコアの重み付き幾何平均 | Xpress 10.0 (2026/perregaard)、Shah & Dey arXiv 2507.09455 | 積 √(D·U) をやめて min(D,U)^0.4·max(D,U)^0.6 にする。打ち切りの起きそうな問題に使う | 全体 2%、難しいモデル 3% | **無い**。積は `pseudocost.rs:367` (eps 1e-6) |
| 強分枝の予算を restart まで絞る | HiGHS v1.16 PR #3213 | restart を 2 回するまで、強分枝の反復上限を 1/4 にする | 大きい集合で 4.1% (初期テストは時間 7%、ノード +8%) | **無い**。上限は 4×平均ノード反復で 10〜500 (`solver.rs:22169`)、lookahead は 9 |
| Probabilistic lookahead | SCIP 10 §3.7.2 | 強分枝の候補評価を打ち切る数を、木の確率モデルから決める | 「時間・木とも減」(数値は文献側) | 弱い (lookahead は固定 9)。PLSB の試作 (既定 off) は +1.1% で揺れの範囲 (`plsb_20261110.md`) |
| Ancestral pseudocosts | SCIP 10 §3.7.1 | 1 段下の LP 改善を γ=0.2 で親の分枝変数にも足す | 記載なし。既定 off | 無い (`highsloss2_20261113` §D2d に案だけ) |
| GMI 品質による分枝 | Turner ほか arXiv 2306.06050、SCIP 9 §3.5、Gurobi 11、Xpress 9.5 | split から得られる GMI の efficacy を hybrid スコアに加える | SCIP の影響問題で −4%、Gurobi 0.3%、Xpress 0.2〜0.3% | 削除済み。`BRCUT` は +2.3% で効かなかった (`brcut_20261110.md`) |
| intersection cut の深さで強分枝候補を並べる | Xpress 9.5 | restart 後だけ、CD スコアを同点時の決め手に使う | 0.2〜0.3% | 無い |
| ノード選択の改良 | Xpress 9.5 | 非公開 | 2.1% / 3.2% | 同等 (hybrid estimate と plunging、`queue.rs`) |
| 伝播させた擬コスト | Gurobi 11 | 非公開 | 1.0% | 不明 (中身が非公開) |
| SOS・暗黙 SOS・一般化 disjunction の分枝 | Xpress 9.5、COPT 7.2 | 非公開 | Xpress の暗黙 SOS は 0.5% | 無い (MPS の SOS も読まない) |

### 1.2 前処理

| 技術 | 出典 | 中身 | 報告された効果 | 当方 |
|---|---|---|---|---|
| 列方向の係数消去 | Xpress 9.5 | 自由変数 x1 を z = x1 − δx2 に置き換え、非零が最小になる δ を選ぶ。整数は δ = ±1 だけ | 1.0% / 2.0%、影響 17%、影響モデルで 9〜10% | **無い** (行方向の sparsify は既定 `SPARSIFY_LATE=s`) |
| Overlap substitution | Optverse 2.0 | 複数の行に共通する部分和を新しい変数に置き換える | 記載なし | 無い |
| Solution enumeration | HiGHS v1.13 PR #2695 | 変数 8 個以下の純 2 値行の全解を列挙し、固定・限界強化・代入をする | 約 1%、+6 問 | 削除済み。`HO3_ENUM` は 58 問での害と時間で不採用 (`presolve2_20261111.md`) |
| Fourier–Motzkin 消去 | HiGHS v1.16 PR #3255 | MIP で 1 回だけ。条件の細部は未読 | 約 1% | 無い (history:4999 に「安い前処理を超える」とある) |
| Aggregated implications | Chen ほか arXiv 2607.04313、HiGHS PR #3264 | 含意を 1 本の不等式に集め、係数の持ち上げと行の限界に使う | HiGHS で −4%、ノード −6% (論文)。PR では平均中立で、2 問が新しく解けた | 弱い。含意は CLQPRB と VBCLQ で前処理に使うが、行への集約は無い |
| Probing 中の dual fixing | HiGHS v1.16 PR #3244 | probing の各分岐で費用 0 の変数を双対固定し、さらに伝播する | 初期 1.5%、大きい集合では中立 | 無い |
| Clique table を前処理中も保つ | HiGHS PR #3312、PaPILO 3 の clique merging | 代入に追従する clique table。クリークを貪欲に拡張し、冗長なものを消す | 時間は中立、ノード −5% | 弱い〜同等 (`extend_clique_rows`、常駐の table は無い) |
| Dominated columns の圧縮 | PaPILO 3.0 | 支配関係を有向森に圧縮し、トランザクションを減らす | 1000 万変数級の問題がメモリ超過から解けるようになった | 0-1 列は同等 (`DOMCOL`)、他は無い |
| TU 部分行列による implied integer | SCIP 10 §3.2.1 | ネットワーク行列の判定で、まとめて implied integer にする | 検出は 3.3→18.8%、速さは中立。既定 off | 試作 (既定 off): `IMPLINT_TU2` は害あり (`implint_tu_20261110.md`) |
| Singleton column stuffing | HiGHS v1.13 | Gamrath 2015 | MIPLIB ではほぼ効果なし | 無い (presolve/stuffing.rs は LP 用) |
| 二重連結成分、行の分解、knapsack 行のリフト | COPT 8.0 | 名前のみ | 内訳なし | 無い |
| 区分線形 (PWL) の検出 | COPT 7.2 | 凸と SOS2 の PWL を検出して専用処理をする | 記載なし | 無い |
| on/off 制約の係数縮小 | Gurobi 13 | DC-OPF 向け。OBBT で x ≤ U を x − U·y ≤ 0 に縮める | 記載なし | 弱い (係数強化で M は縮めるが、OBBT は診断だけ) |
| 連結成分ごとに解く | COPT 9.0 | 成分ごとの難しさを測り、別の B&B で並列に解く | 影響 5%、影響問題で 15% | 同等 (`COMPSPLIT`、12-01 既定) |

### 1.3 カット

| 技術 | 出典 | 中身 | 報告された効果 | 当方 |
|---|---|---|---|---|
| 第 2 の根カットループ | Xpress 10.0、Fischetti ほか MPC 2016 | 別の LP 基底からのループを裏で回す。共有は片方向で、送るカットは強く絞る | 3%、>100 秒で 5% | 試作 (既定 off): `OPTFACE_PARCUTS` は 58 問で既定より良くない (`optface_cuts_20261105`)。裏のカット (並列) は既定 |
| LP 解の軌跡でカットループを止める | Xpress 9.8 | 分数解の列が一定の向きに動いていれば進捗ありとみなす | 1% | 無い。停止規則は ROOTSTOP・STALL_GAIN・FRACSTALL などを試し、全部閉じた |
| cover の超加法的リフティング | Xpress 9.5 (Letchford–Souli 2019) | 超加法関数で一括リフトし、逐次リフトと良い方を取る | 影響 13.6%、影響モデルで 2% | 弱い。extended cover が既定。lifted cover は試作 (既定 off) で差は揺れの範囲 |
| MCF カットの再実装 | Xpress 9.5 | 非公開 | 0.5% / 0.8% | 同等 (`mcf.rs`) |
| Mixing (path) cuts | Gurobi 11、SCIP 8 §3.3 | 変数上下限の関係から mixing 不等式を作る | Gurobi 0.5〜1.2%。SCIP は全体で中立、ロットサイズで 20% | 無い (HiGHS の path の移植で mixing を除いた。sp150x300d では差なし) |
| Master knapsack cut | Gurobi 13 | Σ i·x_i = n の多面体の facet | 影響は MIP の約 2.7% | 無い |
| Flower 不等式 | SCIP 10 §3.5 | AND や積の項の多重線形ハイパーグラフから k-flower を作る | 影響 MILP で −15%、PB で −19%、全体は中立 | 無い |
| Strong CG、relax-and-lift | Optverse 2.0 | 名前のみ | 記載なし | 無い |
| 単一機械スケジューリングのカット | HiGHS v1.16 PR #2990 | big-M の対の disjunction を検出し、妥当不等式とクリークを pool に入れる | motu が数時間から 1〜2 秒に。全体で約 1% | 無い |
| Lagromory | SCIP 9 §3.4.1 | GMI をラグランジュ項として目的に入れ、別の基底からカットを集める | 難しい問題では速いが全体では改善なし。既定 off | 無い |
| CMIR の係数強化 | HiGHS v1.11 PR #2333 | 標準の f_j > f_0 側の補正 | 小さい | 同等 (`cuts.rs`) |

### 1.4 衝突・対称性・restart

| 技術 | 出典 | 中身 | 報告された効果 | 当方 |
|---|---|---|---|---|
| Cut-based (cMIR) 衝突解析 | Mexi ほか arXiv 2410.15110、SCIP 10 §3.4 | 伝播の理由を MIR で縮約して resolve し、1-UIP まで進める | SCIP で −5%、>1000 秒で −15%、+8 問。SCIP では既定 off | 試作 (既定 off): `CUTCONF` は 58 問で −0.4% [−4.8, +4.1] (`cutconf_20261110.md`)。グラフ型と pool は同等寄り |
| 非 2 値への対称性処理の一般化 | SCIP 9 §3.1.1、van Doornmalen–Hojny arXiv 2211.01295 | lexicographic reduction・orbitopal reduction と orbital fixing を併用し、一般整数にも使う | 5.9%、>1000 秒で 25.4% (追加時点) | orbital fixing と orbitope は同等。LexRed は試作 (既定 off): 併用時の誤答で 11-18 に既定から外した (`lexred_20261118`) |
| 反転・符号付き置換の対称性 | SCIP 9 §3.1.2・10 §3.3.1 | 符号反転を含む対称性を扱う | 記載なし | 試作 (既定 off): `SYMREFL` で増えるのは 203 問中 12 問 (`reflsym_20261112.md`) |
| restart をまたいで持ち越す情報 | Xpress 9.5、HiGHS PR #3209 | 非拘束のカット、含意を持ち越す | Xpress 0.3%、HiGHS は中立 | 弱い。カットは持ち越すが、根の restart で擬コストと衝突を捨てる。`RESTART_PC` は削除済み |

### 1.5 解探し (ヒューリスティクス)

| 技術 | 出典 | 中身 | 報告された効果 | 当方 |
|---|---|---|---|---|
| Fix-Propagate-Repair | Salvagnin・Roberti・Fischetti MPC 2025、Xpress 9.5、HiGHS (Spoorendonk arXiv 2609.22938) | 固定と伝播の各段で、WalkSAT 型の修復をする | Xpress の影響モデルで 8.5%。HiGHS では FJ の解を 16 問で改善 | 削除済み。`FPR` は 58 問で +1.6%、最初の解は早くなるが終わる時間は変わらない (`fpr_20261110.md`) |
| FJ → Local-MIP の 2 段、共通の受け口と予算 | HiGHS (Spoorendonk 2026) | FJ・Local-MIP・FPR・Scylla を seed の違う worker で回す | mipfeas の primal integral −23.7% (調整外の 143 問では −12.9%)。単体で解けた数は FJ 146 対 Local-MIP 160 | FJ・Local-MIP とも有り (中身は EwwjY) |
| 共有の解 pool からの局所探索の再開 | ReXi (Mexi–Rehfeldt arXiv 2609.05954)、ParLS-PBO (CP 2024) | 停滞したら pool の最良解から再開する。目的 cutoff を共有する | ParLS-PBO で pool 共有を外すと MIPLIB の #win が 199→137 | **弱い**。Local-MIP は自分の最良解からだけ再開し、主の暫定解は受け取らない。主の解から磨く試作 (ROOT_LMIP・PRECHAIN など) は既定 off |
| LP 解の丸めから局所探索を始める | cuOpt (Fnaw)、CHAP arXiv 2605.05086 | PDLP の近似解を丸めて開始点にする | cuOpt: FP と組み合わせて 205→220.7 問 | 前半は無い (診断だけ。LP 解から始めると値が 2000〜4000 悪かった、`physlpdist_20261024.md`)。FP の後の局所探索は同等 (stage 3 は既定) |
| 実行不能解からの RINS | Gurobi 13 | 丸めた根 LP 解、実行不能な MIP start、sub-MIP の誤差解を参照に使う | 記載なし | **無い** (`RESTART_REF` は削除済み) |
| Pre-root 並列ヒューリスティクス (ACS 型)、根で軽い B&B を裏で回す | Xpress 9.6〜10.0 | F-MIP と O-MIP の交互の sub-MIP、Join-MIP。根で軽い木探索を裏で回す | 軽い B&B は全体 2%、難しいモデル 3% | 弱い。ACS は見送り (`heur_sub_20261023`)、PRECHAIN は +0.8%。根の裏の B&B は無い |
| Kernel search | SCIP 10 §3.6 | 非零の変数を kernel、残りを被約費用で bucket に分け、順に sub-MIP を解く | 数値なし。既定 off | 無い |
| PDLP の解を fix-and-propagate の指針に | Kempke–Koch arXiv 2503.10344、Gurobi 14 (Rothberg arXiv 2607.14483) | 低精度の LP 解で固定の順と値を決める | 超大規模で効く。Gurobi では MIPLIB で優位なし | 試作 (既定 off): `TPRE` の p・pl |
| PB の局所探索の工夫 | DLS-PBO (CP 2024)、NuPBO (CP 2023)、AutoPBO arXiv 2509.04007 | 動的比 p: K 歩ごとに実行可能解が出たかで、目的の重みを ×/÷inc する。違反量を正規化した罰、極性密度 | DLS-PBO は LS-PBO に対し #win 854→1354 | 無い・弱い (EwwjY の受け持ちに近い。名前だけ渡す) |
| Feasibility Pump の改良 | Mexi・Berthold・Salvagnin EJCO 2023 | 複数の整数参照ベクトル、目的のスケーリング | 解の質 +29%、時間 −4% | 本体は同等、改良は弱い |
| bandit で LNS を選ぶ | SCIP 9 §3.3.3、Chmiela CPAIOR 2023 | オンライン学習 | >1000 秒で 4% | 同等 (ALNS-CP の UCB は既定) |

### 1.6 並列・LP

| 技術 | 出典 | 中身 | 報告された効果 | 当方 |
|---|---|---|---|---|
| 解・限界を共有する concurrent (ReXi) | SCIP 11 (arXiv 2609.05954) | 設定の違う 8 本を競争させる。primal bound は atomic。限界は 32 個に分けた配列で共有し、局所探索の worker を足す | SCIP 10 比 1.7 倍、+24 問 | 弱い。解と下界の共有はあるが、portfolio は試作だけ |
| 決定的な並列 B&B | HiGHS v1.16 PR #3192・#3406、Para-B&B arXiv 2604.09556 | worker ごとに準備したノード、同期したカット・衝突の pool | HiGHS は 8 スレッドで 6.5%。Para-B&B は 8 スレッドで 2.17 倍 | 無い (木の並列は非決定的) |
| 決定的な早期終了 | HiGHS PR #3124 | どれかの worker が最適を示したら全体を止める | 3% の問題で 5% | 無い |
| 根 LP の並行 (simplex と barrier) | COPT 9.0 | 決定的に競争させる | 根 1.22 倍、MIP 全体で約 3% | 同等 (`ROOTLP3=e`) |
| LU を使い回す hot start | COPT 8.0〜9.0 | 戻るときも LU を作り直さない | 約 5% | 強分枝は同等、ノード切り替えは弱い (`mip_lp.rs:2023`) |
| dual simplex の ratio test の並列化 | Gurobi 14 | 列を分けて並列に絞る | 難しい LP で 20% | 無い (rayon の手間が勝った、history:34) |
| GPU PDLP を根や解探しに | COPT 7.2、Gurobi 14、Xpress 10 beta | — | MIP への効果は限定的か、記載なし | cuOpt (Fnaw) の受け持ち |

### 1.7 受け持ち外 (名前だけ)

- CP-SAT (HJZ2・Gm3w・JJTM・HNG2・J4XT): ViolationLS (CPAIOR 2024) を含む。
- cuOpt (Fnaw): GPU Local-MIP (arXiv 2510.20499) を含む。
- Exact・RoundingSat (H7if): SCIP 10 の exact mode (通常版の約 10 倍遅い)、OraSLS を含む。
- FJ・Local-MIP の中身 (EwwjY): Local-ILP、Local-MIP の AIJ 版、ParaILP、CHAP の best shift、HiGHS の FJ の符号の誤り 2 件 (Spoorendonk 2026) を含む。
  - HiGHS の FJ の誤りは「係数が負の行で区間の向きが逆になる」と「目的の符号」。`fj.rs` は HiGHS の移植なので、同じ誤りを持っていないか EwwjY が確かめる価値がある。

## 2. 取り入れる順 (無い・弱いもの、見込み ÷ 手間)

どれも閾値を足さず、スレッド数によらない形にする。過去に不採用だったもの (FPR、BRCUT、HO3_ENUM、CUTCONF、OPTFACE_PARCUTS、RESTART_PC、ACS、TU2) は、新しい根拠が無い限り順位から外した。

1. **分枝スコアの重み付き幾何平均** (Xpress 10、Shah & Dey)
   - 内容: `pseudocost.rs` の積 D·U を min^0.4·max^0.6 にする。
   - 手間: ほぼ 1 行。閾値なし。決定的。
   - 見込み: 全体 2%、難しいもので 3%。当方の強分枝のスコア (`solver.rs` の SB の比較) にも同じ式を当てる。
   - 注意: Xpress は「打ち切りの起きそうな問題に」使っている。最初は場合分けなしの一律の形で計る。
2. **主の暫定解を局所探索へ渡し、停滞したら pool の最良解から再開する** (ReXi、ParLS-PBO)
   - 内容: Local-MIP の再出発の点を「自分の最良」から「全体の最良 (RENS・RINS などの解も含む)」に変える。
   - 手間: 受け渡しの口が要るので中くらい。スレッド数によらない (再出発の規則だけ)。
   - 見込み: 報告で唯一大きく効いた ablation (199→137)。EwwjY と相談して切り分ける。
3. **実行不能解からの RINS** (Gurobi 13)
   - 内容: 暫定解が無いときに、根 LP の丸め、または FP・FJ の最良の違反点を参照点にして RINS を回す。
   - 手間: 既存の RINS の参照解を差し替えるだけで小さい。閾値なし。
   - 見込み: 数値はない。「最初の解が遅い」問題 (cuOpt・Fnaw の表で弱い所) に効く。
4. **強分枝の予算を restart まで絞る** (HiGHS #3213)
   - 内容: 根の restart が終わるまで、SB の反復上限を下げる。
   - 手間: 小さい。「2 回」「1/4」は HiGHS の定数なので、まず「restart 前は最初の 1 回だけ下げる」のような定数の少ない形にする。
   - 見込み: 4.1%。
5. **列方向の係数消去** (Xpress 9.5)
   - 内容: 既定の行方向 sparsify の列方向版。自由な (または整数で δ = ±1 の) 列の差し替えで非零を減らす。
   - 手間: 中くらい。後処理 (postsolve) の式が要る。
   - 見込み: 影響モデルで 9〜10%、全体 1〜2%。
6. **probing 中の dual fixing** (HiGHS #3244)
   - 内容: `probe` の各分岐で、費用 0 の変数を錠で固定してさらに伝播する。
   - 手間: 小〜中。
   - 見込み: 大きい集合では中立なので順位は低め。
7. **含意の集約で行と係数を強める** (Chen ほか、HiGHS #3264)
   - 見込みは −4% (論文) と中立 (PR) で揺れる。CLQPRB・VBCLQ との重なりを先に確かめる。
8. **構造特化のカット**: 単一機械スケジューリング (HiGHS #2990)、mixing、flower
   - 当たる問題では桁で効くが全体では中立。当方の負け問題に該当構造があるかを先に数え、あれば上げる。
9. **ancestral pseudocosts** (SCIP 10)
   - 手間は小さいが、効果が記載なし・既定 off なので低い。

参考 (順位外):
- 決定的な並列 B&B と ReXi 型の concurrent は効果が大きい (1.7 倍、2.17 倍) が、手間が大きく構成の話になる。並列の方針を決める側 (親) に判断を任せる。
- PB の局所探索の動的比 p は数行で入るが、Local-MIP の中身なので EwwjY に渡す。

## 3. 試作 3 件 (2026-12-02、既定 off)

親の依頼で、2 節の案 1・3・4 を環境変数の試作にした。案 2 は EwwjY の受け持ち。台本と結果は `proto/` にある。

| 環境変数 | 中身 | 場所 |
|---|---|---|
| `ENOMOTO_MIP_WPROD` (案 1) | 分枝の得点の両側の積 D·U を min^0.8·max^1.2 にする。重み付き幾何平均 min^0.4·max^0.6 の 2 乗で、並びは同じ。正規化 (平均の積との比) の次数を変えないように 2 乗している | `pseudocost::gain_prod`。擬似費用の積 (`score`・`hybrid_x` の ps と ps_avg) と強分岐の実測の積 (solver.rs の 4 か所)。推論・打ち切り・衝突の項の積は変えない |
| `ENOMOTO_MIP_INFRINS` (案 3) | 外側の求解で FP が解なしで終わったら、LP 解にいちばん近かった丸めの点 (実行不能) を `infeas_ref` に残す。暫定解も参照解もないとき、根の RINS の相手にする | `feasibility_pump` の末尾、`rins_inner`、根の RINS の呼び出しの条件 |
| `ENOMOTO_MIP_SBRESTART` = 文字 (案 4) | 強分岐の子の LP の反復上限 `sb_iter_limit` を 1/4 にする (下限 10)。`0`: 再スタート前の外側の根だけ。`a`: 再スタートがまだありうる求解の全ノード (HiGHS の形に近い)。`2`: `a` を再スタート 2 回目まで | `select_branch_inner` |

### 3.1 確かめ

- cargo test: 433 通過、失敗 0。
- check_default: 既定では 6 問とも基準と一致。3 件を全部付けると mik-250-20-75-4 (3969 → 4249) と markshare_4_0 (216850 → 252692) のノード数が変わる。目的値は同じ。
- fuzz: 3 件を全部付けて (SBRESTART=a) `proto/fuzz.sh` を回した。release019 と同じ 7 組で、誤答は 0。
  - fuzz_tiny: 400 + 400
  - fuzz_highs: 300
  - fuzz_objint: 1000 + 1000
  - fuzz_slack: 1000 + 1000

### 3.2 手元の前後比べ (P の数題、種 1、60 秒)

- 1 スレッド (`proto/ab_P.jsonl`、13 問):
  - 時間 +1 秒の SGM 比 (既定 = 1): wprod 1.007、sbr0 1.004、sbra 1.04、infrins 0.985 (8 問)。
  - 1 スレッドは決定的だが、道筋が 1 本変わるだけで大きく振れる。例: roll3000 は sbr0 で時間切れ (既定は 56 秒)。10teams は sbra で時間切れ (既定は 42 秒)。
- 4 スレッド (`proto/ab_P4.jsonl`、8 問):
  - wprod 0.913、sbr0 1.024、sbra 1.05。
  - wprod の内訳: roll3000 は 38.9 → 28.0 秒、10teams は 10.4 → 5.8 秒、timtab1 は 17.7 → 21.1 秒。4 スレッドは揺れが大きいので、1 回ずつの比べでは決められない。
- INFRINS:
  - 58 問を 1 スレッド・30 秒で走査した (`proto/scan_infrins.jsonl`)。FP が解なしで終わったのは 10teams・timtab1・neos-1456979 の 3 問だけで、どれも根の RINS までに別のヒューリスティクス (ダイビングなど) が暫定解を出していた。実行不能な点からの RINS が回った問題は 0 問。
  - 4 スレッドの infrins の差 (10teams 10.4 → 27.2 秒など) は、働いていないので揺れだけ。
  - 当方では根の FP の後のヒューリスティクスが厚く、「FP の後も暫定解がない」状態がほとんど起きない。案 3 は、P では効く場面がないと分かった。
  - Gurobi のもう 1 つの使い方 (実行不能な MIP start、sub-MIP の誤差解を参照にする) は、当方では MIP start を使う計測がないので試していない。

### 3.3 見立て

- **WPROD**: 1 スレッドで中立 (1.007)、4 スレッドで 0.913。P・240 の全体の計測に回す価値がある。閾値なし・スレッド数によらない。
- **SBRESTART**: `0`・`a` とも 1 スレッドで中立から悪い (1.004・1.04)、4 スレッドでも 1.02・1.05。`a` は再スタートしない問題で木の全部の強分岐を弱めるので悪い。`0` は根の強分岐しか変わらず、効く場面が小さい。HiGHS の 4.1% は、強分岐が当方より重い (反復上限の決め方が違う) ことによるものと見る。全体の計測には回さない案。
- **INFRINS**: 働く場面が 0 問なので、全体の計測には回さない。

### 3.4 5〜9 の数え上げ (案 8 の構造特化カット)

`proto/count_sms.py` で手元の .miplib_cache の 111 問を数えた。行が 3 項で 2 列の係数が ±a、残り 1 列が 0-1 の「順序の行」の対 (HiGHS PR #2990 の単一機械スケジューリングの形) がある問題は次の 3 問 (`proto/count_sms.out`)。

| 問題 | 対の数 |
|---|---|
| supportcase26 | 396 |
| rocI-4-11 | 44 |
| traininstance6 | 13 |

HiGHS が例に挙げる neos-3046601-motu は手元にない。240 問の全部を数えるには、問題ファイルの取得が要る。

- supportcase26 は P の 1 問。今の結果で SCIP より遅いかを見てから、案 8 の順位を決める。
- 5〜7・9 は、前処理の後の形で数える必要があるので、まだ数えていない。

## 4. 比の規則 (Le Bodic & Nemhauser 2017) の試作 `ENOMOTO_MIP_WPROD=r` (2026-12-02、既定 off)

親の追加の依頼 (利用者の指示)。"An abstract model for branching and its application to mixed integer programming" の母数のない比の規則で、分枝の得点を計算する。

### 4.1 中身

- 2 つの子の下界の上がり (l, r) から、φ^(−l) + φ^(−r) = 1 を満たす φ > 1 を求め、φ が小さい列を選ぶ。
- 入れた所は WPROD と同じ `pseudocost::gain_prod`。擬似費用の積と、強分岐の実測の積に効く。`ENOMOTO_MIP_WPROD=r` で比の規則、ほかの値で WPROD になる。
- ln φ は (l, r) を c 倍すると 1/c 倍になる。そこで (1/ln φ)² を得点にした。D・U の 2 次の同次式なので、`hybrid_x` の正規化 (平均の積との比) にそのまま入り、並びは φ の小さい順と同じ。
- 尺度は大きい方で割ってそろえる: a = 小 / 大 として e^(−a y) + e^(−y) = 1 の根 y を求め、1/ln φ = 大 / y。
- 解き方 (`ratio_rule_y`):
  - 根は [ln 2, ln 2 / a] にある。
  - 初期値は、a が小さいときの近似 t ≈ a ln(1/t) (t = e^(−y))。
  - ニュートン法で解き、括りの外に出たら二分法。ニュートンの一歩が相対 1e-12 以下で止める。
  - 単体の測り (`ratio_rule_tests`、a を 1e-6〜1 に散らした 10 万回) で 1 回あたり約 185 ns。ニュートン法 4〜6 回で、最初の形は約 1.1 µs だった。
- 0 と ∞ の扱い:
  - 改善なし (0) は、ほかの得点と同じく下限 1e-6 に寄せてから計算する。φ は大きくなり、得点は小さい。
  - 片側が実行不能 (∞) なら φ = 1 なので、得点を最大 (f64::MAX) にする。
  - 当方の強分岐は、実行不能の子をこの得点に回す前に固定で処理する所が多い。

### 4.2 確かめ

- cargo test: 435 通過、失敗 0。根の確かめと手間の測りの単体テストを足した。
- check_default:
  - 既定では一致。
  - `WPROD=r` では exp-1-500-5-5 (9 → 8)・mik-250-20-75-4 (3969 → 4577)・markshare_4_0 (331871 → 276966) のノード数が変わる。目的値は同じ。
- fuzz: `proto/fuzz_ratio.sh` (`WPROD=r`、release019 と同じ 7 組) で誤答 0。

### 4.3 前後比べ (既定・WPROD・比の規則を同じビルドで、種 1、60 秒)

3 節の後に merge が入ったので、既定と WPROD も回し直した (`proto/ab_R1.jsonl`・`ab_R4.jsonl`)。数字は時間 +1 秒の SGM 比 (既定 = 1)。

| | WPROD | 比の規則 |
|---|---|---|
| 1 スレッド (13 問) | 0.973 | 1.029 |
| 4 スレッド (8 問) | 0.976 | 1.162 |

- 比の規則が良かった問題 (1 スレッド):
  - mzzv42z: 既定とWPROD は時間切れ、比の規則は 57.4 秒で最適。
- 比の規則が悪かった問題:
  - 1 スレッド: roll3000 が 54.9 秒 → 時間切れ。misc07 が 4.7 → 6.3 秒。
  - 4 スレッド: 10teams が 8.5 → 19.2 秒。timtab1 が 21.2 → 31.4 秒。
- WPROD が良かった問題:
  - 1 スレッド: 10teams が時間切れ → 35.4 秒。
  - 4 スレッド: roll3000 が 40.7 → 28.6 秒。
  - 3 節の回でも 4 スレッドの roll3000・10teams で良かった。
- 手間: mas74 (1 スレッド、ノードの安い問題) の 60 秒のノード数は 既定 183598・WPROD 188035・比の規則 167045 で、比の規則は約 9% 少ない。
  - φ の計算が、安いノードの問題では分枝の選びの時間に見える大きさになっている。
  - 擬似費用の得点は候補ごとに毎ノード計算するので、1 回 185 ns × 候補の数が効く。
  - 減らすなら、φ を擬似費用の更新のときだけ計算して持つ形がある。

### 4.4 見立て

- 比の規則は、この数題では既定より悪い (1 スレッド 1.03、4 スレッド 1.16)。安い問題では手間も見える。
- 論文の比の規則は、木の大きさの見積もりで並べる規則。当方の `hybrid_x` は、擬似費用の項を推論・打ち切りの項と混ぜて正規化している。その混ぜ方の中では、得点の形が積より尖る (片側が小さい列を強く下げる) 効き方になっているとみられる。
- **WPROD は P・240 の全体計測の候補入り** (2026-12-02、利用者の判断。0.4・0.6 は経験の値であることを承知のうえ)。全体の計測は、今の 240 問の計測が終わってから、ほかの候補とまとめて組む。比の規則 (`r`) は全体の計測に回さず、選べる値として残す。
- 次に回すとすれば WPROD (2 つの回で 1 スレッド 1.007・0.973、4 スレッド 0.913・0.976) を P・240 の全体の計測に。比の規則は全体の計測には回さない案。

## 5. 案 5〜7・9 の数え上げ (前処理の後の形、P の 58 問)

`proto/count_pre.py` で P の 58 問を前処理の後の形で書き出して数えた。書き出したのはクリーク行の拡張・冗長行の削除の後 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2`、`STOP_AFTER_SYM` で止める)。結果は `proto/count_pre.jsonl` (58 問とも書き出せた)。

- **案 5 (列方向の係数消去)**: 前処理の後で自由な列 (上下限とも無限で 2 項以上) を持つ問題は 0 問。非零が減る組も 0。
  - 元の問題でも、自由な列があるのは 6 問・各 1 列だけ: physiciansched6-2・roll3000・swath1・misc07・rout・blp-ar98。目的の値を受ける列とみられ、前処理で消えている。
  - Xpress の形 (自由な列の差し替え) は、P では当たる問題がない。**順位から外す。** 整数の上下限のある列まで広げる形 (z = x1 − δx2 の上下限が行になる) は、Xpress の資料の範囲を超えるので数えていない。
- **案 6 (probing 中の dual fixing)**:
  - 目的の係数が 0 の (固定されていない) 整数列がある問題は 29 問。そのうち整数列の半分以上が 0 費用なのは 18 問で、neos-911970・ns1116954・roll3000・swath1・30n20b8・pk1・assign1-5-8 などは全部が 0 費用。
  - probing の各分岐で錠の数え直しから固定できる列があるかは、ここでは数えていない。前処理の双対固定で既に固定できるものは残っていないので、分岐の中で錠が外れる列だけが対象になる。
  - 当たりうる問題は多いので、試作の価値は残る (HiGHS では大きい集合で中立)。
- **案 7 (含意の集約)**:
  - 変数の上下限の行 (2 項で片方が 0-1) がある問題は 18 問。行の 10% 以上を占めるのは 16 問。
  - 割合の高い問題: h80x6320d 97%、p200x1188c 86%、rout 79%、mc11 79%、sp150x300d 79%、gr4x6 71%、ran14x18-disj-8 56%、beavma 55%。
  - 固定費用の流れの形 (x ≤ u·y) の問題に集中している。当方は VBCLQ・CLQPRB でこれらを前処理に使っており、行への集約 (Chen ほか) で上積みがあるかは、h80x6320d・mc11 などの負け問題で試すのが早い。
- **案 9 (ancestral pseudocosts)**: 構造に依らない規則なので、数え上げの対象はない。
- **案 8**: 3.4 節のとおり、手元の 111 問で 3 問。

並べ直すと、手元の P で当たる問題が多いのは案 6 (29 問) と案 7 (18 問)。案 5 は当たる問題がない。
