# gap_others: 他のソルバーが解けて、当方が解けない・大きく遅い問題 (2026-12-03、親 HEAD5 の依頼・利用者の承認済み)

新しい計測はしていない。既存の結果だけを使った。外へは何も送っていない。

- 台本: `gap.py` → 出力 `gap.txt` (問題ごとの全表)・`gap.json` (問題ごとの値と、これまでの調べのディレクトリ `known`)。
- 当方: rel240 (240 問・600 秒・種 1、DLSTRICT の取り直しで差し替えた後)。主に def_t4 を使い、def_t1・cand_t4 も添えた。
- 手元の HiGHS 1.15.1 (vshighs_20261117、4 スレッド) と手元の SCIP 10.0.2 (vsscip_20261117、逐次) は、Mittelmann の 186 問だけにある。
  計測の機械は rel240 と違いうる。
- Mittelmann (COPT 9.0・Optverse 2.0.1・HiGHS 1.16・SCIPCO・FiberSCIP・SCIP、12 スレッド・7200 秒、加工した問題) は参考。
  秒を F = 0.79 で割って手元の 600 秒相当に直した (analysis/bench_pos_20261202)。

## 1. 一覧の大きさ

- **A**: 当方 def_t4 が解けず、手元の HiGHS か COPT (600 秒相当) が解けた問題。**89 問**。
  - 手元の HiGHS が解けたのは 5 問だけ: neos-873061・satellites2-40・satellites2-60-fs・sct2・uccase12。
  - 公開のソルバー (手元の HiGHS・SCIP、Mittelmann の HiGHS・SCIPCO・FiberSCIP・SCIP) のどれかが解けたのは 35 問。
  - **残りの 54 問は COPT (と Optverse) だけが解けた。**
- **B**: 両方解けて、当方 def_t4 が 5 倍以上遅い問題。**36 問**。
  - 手元の HiGHS より 5 倍以上遅い問題は **0 問**。B はすべて COPT との差。
  - B の 36 問のうち 25 問では、当方の方が手元の HiGHS より速い (HiGHS が解けない問題を含む)。
- 型ごとの数 (A・B、カッコ内は 240 問中の数): 0-1 は 16・4 (45)、整数 (連続なし) は 17・9 (44)、混合は 56・23 (151)。
  A の 0-1 16 問のうち 13 問、整数 17 問のうち 11 問が非零 1e5 以上。大きい問題が多い。
- タグの割合 (A+B / 240 問中) は 0.50〜0.67 で、どのタグにも大きな偏りはない。
  高いのは integer_knapsack (14 / 21)・set_packing (46 / 73)・variable_bound (82 / 133)。

## 2. 負け方で分ける (A の実行可能な 85 問)

ギャップの定義: 主ギャップ = |暫定解 − 既知の値| / max、双対ギャップ = |下界 − 既知の値| / max。1e-4 を越えたら負けとした。
ギャップがどちらも 1e-4 以内なのは gmu-35-50・uccase12 の 2 問 (終わりの証明だけ残る)。

| 負け方 | 数 | 問題 |
|---|---|---|
| **解だけ** (下界は既知の値に届いている) | 13 | academictimetablesmall・peg-solitaire-a3・supportcase18 (0-1)、comp07-2idx・cryptanalysiskb128n5obj16・ns1952667 (整数)、gfd-schedulen180f7d50m30k18・neos-1171737・neos-4647030-tutaki・ns1644855・radiationm18-12-05・supportcase12・triptim1 (混合) |
| **下界だけ** (暫定解は既知の値) | 14 | chromaticindex512-7・chromaticindex1024-7・neos-3555904-turama (0-1)、gen-ip002・neos-2657525-crna・wachplan・k1mushroom (整数)、CMS750_4・csched007・icir97_tension・milo-v12-6-r2-40-1・neos-3046615-murg・rocII-5-11・sct2 (混合) |
| 両方 | 57 | 大きい混合が主 (atlanta-ip・leo1/2・sing44/326・blp-* ほか) |
| 実行不能の証明が終わらない | 4 | bnatt500・neos-3988577-wolgan・neos-2075418-temuka (0-1)。B の fhnw-binpack4-4 も実行不能 |

- **解が 1 つも無い**のは 15 問: academictimetablesmall・app1-2・cryptanalysiskb128n5obj16・gfd-schedulen180f7d50m30k18・
  neos-1354092・neos-2746589-doon・neos-3216931-puriri・ns1644855・ns1952667・peg-solitaire-a3・rail01・rail02・
  satellites2-60-fs・supportcase19・triptim1。
- **根からほとんど出ない** (ノード ≤ 10) のは 12 問: rail01/02・thor50dday・triptim1・neos-848589・savsched1・neos-4532248-waihi・
  ns1644855・supportcase19・square41・gfd-schedule・neos-2075418-temuka。どれも大きい (非零 2e5〜1.4e7)。
  そのほとんどは COPT だけが解ける (Mittelmann の HiGHS も 600 秒相当では解けない)。
- **ノードが多い** (≥ 1e6) のは 7 問: gen-ip002・gen-ip054・gmu-35-50・mad・markshare2・neos-2657525-crna・neos-3046615-murg。
  小さい問題 (非零 ≤ 9e3) ばかり。当方は手元の HiGHS の 3〜10 倍のノードを回すが、下界が上がらない。
- **設定を変えると解ける**: cand_t4 は CMS750_4・brazil3・chromaticindex512-7・gen-ip054・netdiversion・wachplan を解く。
  def_t1 は chromaticindex512-7・netdiversion・triptim1 を解く (**4 スレッドの方が負ける**問題)。

## 3. 型ごとの見立て

`known` の欄 (gap.json) は、その問題を以前に調べた analysis のディレクトリ。印の意味:
**[LCG]** LCG の探索役 (lcg_20261202)、**[core]** core の役 (core_20261202)、**[前処理]** 前処理の打ち切り (longpre_20261202)、
**[cand]** 既定の候補 (DEPDROP・ROWDOM・GFRST・VB_RELAX) で解ける、**[4T]** 1 スレッドでは解ける。

### 3.1 0-1・整数 (連続なし) で、下界は届くのに解が出ない・悪い (13 問中 6 問 + 実行不能 3 問)

- 問題: academictimetablesmall・peg-solitaire-a3・supportcase18・comp07-2idx・cryptanalysiskb128n5obj16・ns1952667、
  実行不能の bnatt500・neos-3988577-wolgan・neos-2075418-temuka (B の bnatt400 も同じ形)。
- 足りないもの: **解探し** (衝突から学ぶ深い探索、LP に頼らない探索)。
  - peg-solitaire・cryptanalysis・ns1952667 は feasibility のタグ (目的が無いか自明) で、解が 1 つ出れば終わる。
  - bnatt400/500 は、実行不能の証明 (と解) に CDCL 型の学習が効く型。
  - comp07-2idx は CP-SAT の core が改善解の 1/3 を出していた (core_20261202)。
- 印:
  - [LCG]: 9 問すべて。
  - [core]: comp07-2idx・cryptanalysis。
  - SCIPCO が解けるのは supportcase18 (218 秒相当)・comp07 (156)・ns1952667 (466)・bnatt500 (52)。
    公開のソルバーにも届くので、目標にしやすい。

### 3.2 0-1・整数で、下界が上がらない (8 問)

- **chromaticindex512-7・chromaticindex1024-7**: 辺彩色。双対ギャップ 0.25 (= 3 色対 4 色) が根から動かない。
  - COPT は 1 秒相当、SCIPCO は 72 秒で解く。対称性の扱いか、彩色の構造の下界 (クリーク・奇数閉路) が足りない。
  - 512 は def_t1 (385 秒) と cand_t4 (158 秒) で解ける。def_t4 だけ解けないので、**4 スレッドの道の運か並列の害**。reg4t_20261202 で既出。
  - 印: [4T] [cand]。
- **gen-ip002・neos-2657525-crna** (一般整数のナップサック型、ノード 120 万〜400 万): 一般整数の MIR・ナップサックの被覆の弱さ、分枝の選び方。
  - gen-ip054 は cand で解ける。
  - crna は双対ギャップが 1 (下界が 0 のまま)。目的の下界を上げる仕組み (目的の行の伝播・カット) が足りない。
- **wachplan・k1mushroom**:
  - wachplan は cand で解ける。
  - k1mushroom は集合被覆で、ノード 93 と少ない。木が回らず根の LP が重い。[LCG] (lcg の README が対象に挙げる)。
- **neos-3555904-turama**: 前処理に 47〜60 秒かかる。根の下界も弱い (0.16)。印: [前処理]。

### 3.3 混合の小〜中 (非零 < 1e5) で、下界が上がらない・木が大きい

- 問題: neos-3046615-murg (非零 1.3e3、双対 0.72)・markshare2・mad・csched007・icir97_tension・milo-v12-6-r2-40-1・
  CMS750_4・sct2・50v-10・lotsize・neos-4954672-berkel・uct-subprob・neos-5107597-kakapo。
- 足りないもの: 小さい混合の問題で、下界を上げるカット (流れの被覆・MIR の集約・多段の集約) と分枝。
  - murg・mad・markshare2 は、ノードを数百万回して下界が動かない。markshare2 は COPT でも 120 秒相当で、特殊な型。
  - murg は Mittelmann の HiGHS が 23 秒相当、COPT が 2 秒相当で解く。**小さいので、カットの差を見るのに向く**。
  - CMS750_4 は cand_t4 で 161 秒、手元の SCIP で 81 秒で解ける。双対ギャップ 0.0079 で残りが少ない。
  - sct2 は手元の HiGHS が 516 秒で解く。双対ギャップ 0.00025 で、閉じ切る終盤の問題。
- 印: [cand] CMS750_4。

### 3.4 混合の大 (非零 ≥ 1e5) で、両方負け・根から出ない (35 問)

- 足りないもの: **LP の速さと根の重さ** (根の LP・カットのラウンド・根の発見法)。
- 根から出ない 12 問 (2 節)、根の LP が遅い ns1644855 (nslp_20261201)、根のカット・発見法が重い neos-873061 (bighighs の型 C)。
- ほとんどは、Mittelmann の HiGHS も 600 秒相当で解けない (COPT だけ)。比べる相手の無い差なので、優先は下げる。
- 例外 (公開のソルバーが解ける):
  - satellites2-40・satellites2-60-fs: 手元の HiGHS が 594・391 秒で解く。当方は解が無いか悪い。treebound_20261201 で既出。
  - uccase12: 手元の HiGHS 534 秒。当方はギャップ 1e-4 以内で、終わりの証明だけ残る。
  - neos-873061: 手元の HiGHS 334 秒。
  - neos-3216931-puriri・neos-2746589-doon: 当方は**解なし**。Mittelmann の HiGHS は 370・261 秒相当で解く。
  - triptim1: 当方 4T は解なし、def_t1 は 196 秒で解く [4T]。Mittelmann の HiGHS は 166 秒相当。
  - map10・s250r10・nexp-150-20-8-5・radiationm18-12-05・neos-4763324-toguru・app1-2 (SCIPCO 46 秒相当、当方は解なし)。
- 印:
  - [前処理] splice1k1 (整数だが大きい。lcg・longpre の対象)。
  - cpsat の調べに出る大きい混合 (ns1760995・rd-rplusc-21・neos-4532248-waihi・neos-4647030-tutaki) は、CP-SAT とは混合で当方が上だった型。

### 3.5 B (両方解けて COPT の 5 倍以上遅い)

- 手元の HiGHS と比べると、5 倍以上遅い問題は 0。25 問では当方の方が速い。B は「COPT との差」だけ。
- 根で解ける (ノード ≤ 1) のに遅い 9 問: irp・nw04・neos-5052403-cygnet・nursesched-sprint02・ex9・supportcase6・piperout-08/27・physiciansched6-2。
  前処理・根の LP・根のカットの効率の差 (COPT は 1〜33 秒相当)。
  - supportcase6 は前処理のかけ直しで 14 秒を使う。印: [前処理] (longpre)。
  - ex9 は [LCG] (lcg の README が対象に挙げる)。
- 木で遅い: 30n20b8・neos-4738912-atrato・graphdraw-domain・gmu-35-40・traininstance6・pg5_34・bnatt400 など。
  - bnatt400 は 4T 263 秒・1T 600 秒超、COPT 2 秒。[LCG]。
  - 30n20b8 の根の双対ギャップ 0.54 は、COPT が 2 秒相当で閉じる。
- cbs-cta は cand_t4 で 56 → 186 秒に遅くなる (候補の害)。candabl_20261202 で既出。

## 4. 深掘りの候補 (見込みと手間)

選び方: 公開のソルバーも解ける問題 (目標が現実的) か、試作の当たりが付く問題で、手元の 600 秒で回せるもの。

| 順 | 問題 | 型・負け方 | 見込み | 手間 | 次の一手 |
|---|---|---|---|---|---|
| 1 | **neos-3046615-murg** | 混合・非零 1.3e3・下界 (双対 0.72、ノード 160 万) | HiGHS (M) 23 秒相当・COPT 2 秒相当。小さいので原因を特定しやすい。小さい混合のカット不足の代表 | 小 | 手元の HiGHS と同じ機械で根の下界・カットの種類を比べる (1 問 600 秒以内) |
| 2 | **triptim1** | 混合・大・4T だけ解なし (1T は 196 秒) | 4T の害を直せば解ける。HiGHS (M) 166 秒相当 | 小〜中 | 4T と 1T の根の解探しのログを比べる [4T] |
| 3 | **chromaticindex512-7** | 0-1・下界 (彩色、0.25 が動かない) | def_t1・cand_t4 では解ける。SCIPCO 72 秒相当・COPT 1 秒相当。対称性・彩色の下界 | 中 (reg4t に既出) | 4T の道の差と、根の下界を動かす部品 (対称性の固定・クリーク) の切り分け [4T] [cand] |
| 4 | **neos-3216931-puriri・neos-2746589-doon** | 混合・解なし | HiGHS (M) が 370・261 秒相当、OPTV は 2・57 秒。根の解探しの弱さの代表 | 中 | 根の発見法 (FJ・RENS・ダイビング) のどこで失敗するかをログで見る |
| 5 | **comp07-2idx** | 整数・解 (主ギャップ 0.4、下界は既知の値) | SCIPCO 156 秒相当・HiGHS (M) 152。CP-SAT の core が改善解の 1/3 | 中 (core の README に材料) | [core] [LCG] の試作の的に入れる |
| 6 | **supportcase18** | 0-1・解 (主ギャップ 0.059) | SCIPCO 218 秒相当・COPT 5・OPTV 1 秒。集合分割のビンパッキング | 小〜中 | 解探しの部品 (LNS・FJ) の当たりをログで見る [LCG] |
| 7 | **CMS750_4** | 混合・下界 (0.0079) | cand_t4 161 秒・手元の SCIP 81 秒・SCIPCO 52 秒 | 小 | cand のどの部品が効くか (candabl の切り分けに足す) [cand] |
| 8 | **satellites2-60-fs** | 混合・大・解なし (双対 0.32) | 手元の HiGHS 391 秒 (同じ機械に近い比べで負ける数少ない問題) | 中 (treebound に既出) | HiGHS の最初の解の出どころと当方の根の発見法を比べる |
| 9 | **gen-ip002** (と gen-ip054) | 整数・下界 (ノード 400 万) | HiGHS (M) 392・133 秒相当。gen-ip054 は cand で解ける | 小〜中 | 一般整数のカット (MIR・被覆) と分枝の比べ |
| 10 | **bnatt500** (と B の bnatt400) | 0-1・実行不能の証明 | SCIPCO 52 秒相当・COPT 9。400 は当方 263 秒・COPT 2 | 中 | [LCG] の段 2 (1-UIP 学習・再スタート) の試金石 |

## 5. 限界

- 当方は種 1 の 1 回だけ。600 秒の際で解けた・解けないは揺れる (chromaticindex512-7 のように設定で入れ替わる問題がある)。
- 手元の HiGHS・SCIP は 2026-11-17 の計測で、rel240 と機械が違いうる。Mittelmann の秒は F で直しただけ。
  スレッド数 (12 対 4) の差は直していない (bench_pos の 9 節)。COPT との差は、その分だけ大きく見えている。
- 主・双対ギャップは、rel240 の行の最後の値 (目的値・下界) と MIPLIB の既知の値から出した。時間の途中の動きは見ていない。
- 新しいログは取っていない。深掘りの候補は、次の段で 1 問 600 秒以内で取る。
