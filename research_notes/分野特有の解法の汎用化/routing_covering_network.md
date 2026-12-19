# 配送・乗務・被覆/分割・ネットワーク設計・施設配置の解法と、汎用 MIP への持ち込み (2026-12-11 調べ)

記号: [確] = この調べで出典のページ (要旨・書誌・MIPLIB の頁) を実際に読んだもの。[書誌のみ] = 書誌は確かだが、本文・数字はこのセッションで読めていないもの (数字を引くときは本文で確かめること)。
「既出」 = analysis/・docs/・research_notes/ の *.md に同じ語が出てくるもの (パスを付けた)。
analysis/dwscan_20261211/ は 2026-12-11 時点でまだ存在しなかった (ls で確認)。汎用の Dantzig–Wolfe そのものは扱わない。

読めなかった外部サイト (セッションの通信の許可に無い): www.dei.unipd.it (Bonami らの CPLEX Benders 論文の PDF)、opus4.kobv.de (Rapid Branching の ZIB-Report)、www.bohrium.com (一般化 Wedelin の要旨)。数字の一部はそのため Gaps に回した。

---

## 問 1: 経路・被覆・ネットワークの手法のうち、大きく効くものはどれか。根拠は何か

### Takeaway
各分野で大きく効いてきたのは、(a) LP を解かずに Lagrange 乗数 (または罰の重み) で回す主解の探し (CFT・Wedelin・3-flip 局所探索)、(b) 被約費用で「核 (core)」を選んで小さな問題を解く方法 (CFT の core・Kernel Search)、(c) 鉄道の線路割当のような巨大な集合分割 LP 向けの「目的を揺らして一気に固定する」潜り (Rapid Branching)、(d) 施設配置・ネットワーク設計の Benders と dual ascent、の 4 系統。数字の根拠がはっきりしているのは CFT (文献の 94 問中 92 問で最適または既知最良) と CPLEX の自動 Benders (分解向きの問題で既定の B&C の約 5 倍速い) と施設配置の Benders (未解決のベンチマークを多数解いた)。

### Cited Findings

**A. 集合被覆の Lagrange ヒューリスティク (Caprara–Fischetti–Toth, CFT, 1999)** — 既出 (名前だけ): analysis/snfmodk_20261107.md・analysis/cutsurvey_20261204/README.md・research_notes/MIP高速化の最新論文/parallel_conflict_sym_decomp.md (いずれも別の論文の文脈。CFT の集合被覆ヒューリスティクスそのものは扱っていない)
- 何か: 被覆の行を Lagrange 緩和し、劣勾配法で乗数を回す。乗数から出る Lagrange 被約費用で列を選んで「core 問題」(小さな列の部分集合) を作り、その上で貪欲法と変数の固定を繰り返す。core は価格付け (pricing) で動的に入れ替える。
- イタリア国鉄 (Ferrovie dello Stato) の乗務スケジューリングから出た、最大 5,000 行・1,000,000 列の集合被覆のために作られた。FASTER コンテストで全問最良値で 1 位。文献の 94 問中 92 問で最適または既知最良、最適値が未知の 18 問中 6 問で既発表のどの解より良い — [確] [IDEAS/RePEc の書誌・要旨](https://ideas.repec.org/a/inm/oropre/v47y1999i5p730-743.html)、[INFORMS の頁](https://pubsonline.informs.org/doi/fpi/10.1287/opre.47.5.730) (Operations Research 47(5):730–743, 1999)
- なぜ効くか (推論を含む): 集合被覆の LP は巨大で退化しやすいが、Lagrange 双対は劣勾配で安く近似でき、Lagrange 被約費用が小さい列だけで良い解がほぼ作れる。LP を解く費用を避けられる。
- 関連: Ceria・Nobili・Sassano (Math. Prog. 81, 1998, doi:10.1007/BF01581106) の同系統の Lagrange ヒューリスティク、Yagiura・Kishida・Ibaraki の 3-flip 局所探索 (EJOR 172(2), 2006, doi:10.1016/j.ejor.2004.10.018) — [書誌のみ]。MIPLIB の core2536-691・core4872-1529 などはこの鉄道の集合被覆の系統 — [確] [MIPLIB core4872-1529 の頁 (検索結果の要約)](https://miplib.zib.de/instance_details_core4872-1529.html)

**B. Wedelin のアルゴリズムと一般化 Wedelin (Bastert・Hummel・de Vries, 2010)** — 未出 (Wedelin・Bastert で grep 0 件)
- 何か: Wedelin (1995) は 0-1 行列・整数右辺の 0-1 IP 向けの Lagrange 型の近似アルゴリズムで、Carmen Systems の航空乗務ペアリングの最適化器の中核として知られる ([書誌のみ] Annals of OR 57, 1995, doi:10.1007/BF02099703)。乗数を行ごとに座標的に更新し、被約費用の符号で各変数の 0/1 を決め、収束しない行には「近似パラメータ」で被約費用をずらして整数解へ押し出す。
- 一般化版は、0-1 行列・整数右辺の制約から、より広い整数計画に拡張したもの。LP 緩和の解を要らない点が利点。「fast」「good」の設定は速さ・解の質で良好に比べられる — [確 (検索の要約)] [INFORMS JoC 22(1), 2010, doi:10.1287/ijoc.1090.0328 の要約 (検索結果)](https://www.bohrium.com/paper-details/a-generalized-wedelin-heuristic-for-integer-programming/811839739626782721-2625)
- Maqrot らの C++ 並列実装では、性能が連続値のパラメータに強く依存すると報告 — [確 (検索の要約)] [Maqrot ら 2018 (PDF)](https://miat.inrae.fr/degivry/Maqrot18a.pdf)
- Feasibility Jump (ENOMOTO にある) は「LP-free Lagrangian MIP heuristic」と題されており、重みを Lagrange 乗数のように扱う点で同系統 — [確] [Luteberget & Sartor, Math. Prog. Comp. 15, 2023](https://link.springer.com/article/10.1007/s12532-023-00234-8)

**C. Kernel Search / Adaptive Kernel Search (AKS)** — 既出: analysis/survey_20261202/README.md (SCIP 10 §3.6 の kernel search として。「数値なし、既定 off、当方に無い」と記録)
- 何か: LP 解で非零 (またはそれに近い) の変数を kernel とし、残りを被約費用などの順に bucket に分け、「kernel + 1 bucket」の制限 MIP を順に解いて kernel を育てる。もとは多次元ナップサックなどの個別問題向け (Angelelli・Mansini・Speranza)。
- AKS は一般の MIP 向けに拡張したもので、CPLEX と比べて良好、解の質と時間のトレードオフを調整しやすい — [確] [EJOR 263(3):789–804, 2017 (IDEAS)](https://ideas.repec.org/a/eee/ejores/v263y2017i3p789-804.html)。エラスムス大学の学士論文が独立に再現・評価している — [確 (検索の要約)] [Bij de Vaate, 学士論文](https://thesis.eur.nl/pub/53555/Evaluating-and-Extending-Adaptive-Kernel-Search-for-General-Mixed-Integer-Linear-Programming-Bachelor-Thesis-Martijn-Bij-de-Vaate.pdf)
- 在庫配送 (inventory routing) への適用で、既知最良を平均で改善 (予備的) — [確 (検索の要約)] 同じ検索結果

**D. Rapid Branching (Borndörfer・Löbel・Weider・Schlechte; 鉄道の線路割当・車両運用)** — 未出 (grep 0 件)
- 何か: 列生成で解く経路結合定式化の LP 緩和 (bundle 法で解く) に、特別な丸め (分枝規則と貪欲なノード選択を組み合わせ、深さ優先で潜る) を合わせた branch-and-bound ヒューリスティク — [確] [Borndörfer・Schlechte・Weider, "Railway Track Allocation by Rapid Branching", ATMOS 2010, OASIcs 14:13–23](https://drops.dagstuhl.de/entities/document/10.4230/OASIcs.ATMOS.2010.13)
- ZIB-Report 12-10 (2012、のち Public Transport 2013) では、交通の大規模問題向けの一般の branch-and-bound ヒューリスティク (潜りの一種) として整理し、線路割当と車両運用計画を応用に挙げる — [確 (検索の要約)] [ZIB-Report 12-10 (PDF, 本セッションでは取得不可)](https://opus4.kobv.de/opus4-matheon/files/1087/ZR-12-10.pdf)
- 中身として「目的を揺らして (摂動して) 1 に近い変数を集合ごとにまとめて固定する」と理解しているが、本文を読めていない (Gaps)。
- **MIPLIB の rail01・rail02 はまさにこの研究室 (Thomas Schlechte、group rail0) の「線路割当を arc coupling で表した問題」** — [確] [MIPLIB rail01](https://miplib.zib.de/instance_details_rail01.html)・[MIPLIB rail02](https://miplib.zib.de/instance_details_rail02.html)。出典は Borndörfer & Schlechte (2007) "Models for Railway Track Allocation"。

**E. 集合分割の整数単体法 (ISUD; Zaghrouti・Soumis・El Hallaoui, 乗務スケジューリング)** — 未出 (grep 0 件)
- 何か: 集合分割の退化を利用し、整数解から整数解へ費用を下げながら動く単体法。単純なピボットで改善できないときは、部分問題で変数の組をまとめて基底に入れる。最大 500,000 変数の問題で、分枝なしで最適整数解が得られることが多いと報告 — [確 (要旨)] [Operations Research 62(2):435–449, 2014](https://publications.polymtl.ca/11385/)。改良版は EURO J. Comput. Optim. 6(2):185–206, 2018 — [確 (要旨)] [DOAJ](https://doaj.org/article/70369344f7704cafbe00834a504a623c)
- 航空乗務・バス運転士スケジューリングで最大 1,600 行・570,000 変数の試験 (Rosat ら) — [確 (検索の要約)] 同上の検索結果。

**F. 施設配置・ネットワーク設計: Benders と dual ascent**
- Fischetti・Ljubić・Sinnl (Management Science 63(7):2146–2162, 2017): 割当変数を少数の連続変数と一般化 Benders カットで置き換え、それまで未解決だった大規模ベンチマークを多数最適に解いた。分離可能な 2 次の割当費用で特に大きく速い — [確 (要旨)] [IDEAS](https://ideas.repec.org/a/inm/ormnsc/v63y2017i7p2146-2162.html)
- Dual ascent: Erlenkotter の DUALOC (施設配置、Operations Research 26(6), 1978, doi:10.1287/opre.26.6.992)、Balakrishnan・Magnanti・Wong (固定費用ネットワーク設計、Operations Research 37(5), 1989, doi:10.1287/opre.37.5.716) — [書誌のみ]。どちらも LP 双対を組合せ的に上げ、双対から出る「被約費用 0 の設備・弧」で主解を作る。数字は本文未確認 (Gaps)。
- Volume algorithm (Barahona・Anbil, Math. Prog. 87, 2000, doi:10.1007/s101070050002) — 大規模な集合分割・被覆の LP を近似で解く劣勾配の改良 — [書誌のみ]。既出の "Volume" 3 件 (analysis/ipmprof_20261204/README.md など) は内点法の体積の別語で、この手法ではない。

**G. ネットワーク構造の自動検出 (MCF separator; Achterberg・Raack, 2010)** — **既出**: analysis/mcf_cuts_20261028.md (SCIP の sepa_mcf.c を `src/mip/mcf.rs` に移植済み、`ENOMOTO_MIP_SEPA_MCF`。多品種の網で根の下界が上がる (ta2-UUE は 120 秒で解けない → 70〜77 秒)、固定費用 1 品種の網ではほぼ効かない、と記録)。

### Inferences
- 分野特有の手法の「大きな効き」は、ほとんどが (1) LP を全部は解かない、(2) 被約費用で列を絞る、(3) 一度に多数の変数を固定する、のどれかから来ている。汎用 MIP の B&C が弱い「LP が重くて根から出られない巨大な 0-1 問題」に、ちょうど当たる。
- 逆に、Benders・dual ascent は下界の改善と大規模な連続部分の消去が主で、主解を早く出す効果は副次的。

### Gaps
- CFT の rail 系 (rail507・rail516・rail582・rail2586・rail4284・rail4872) の問題ごとの時間・値は本文を読めていない。
- 一般化 Wedelin の MIPLIB での数字 (何問・CPLEX 比いくつ) は本文を読めていない (bohrium.com も DOI 先も取得していない)。
- Rapid Branching の手順の細部 (摂動の式、固定の閾値) と数字は、ZIB の PDF が通信の許可外で読めなかった。
- Erlenkotter・Balakrishnan–Magnanti–Wong の数字は未確認。
- 配送 (VRP) の汎用化できる部品 (rounded capacity inequality、Lysgaard の CVRPSEP、ng-route 緩和) は、汎用 MIP からの検出例を見つけられなかった (一般の MIP では容量・需要の行から経路構造を復元するのが難しい。推論)。

---

## 問 2: 構造の自動検出 (被覆・流れ保存・割当・big-M 固定費用の行) で、汎用 MIP に持ち込まれた (持ち込める) ものはどれか。MIPLIB での根拠は

### Takeaway
汎用 MIP ソルバーに実際に入って MIPLIB で数字があるのは、自動 Benders (CPLEX; 分解向きの問題で約 5 倍、ただし改良なしでは既定 B&C に負ける)、SCIP の Benders 枠組み、MCF の検出 (ENOMOTO に試作あり)、Lagrange 型の relax-and-cut (SCIP 9 の Lagromory; 難問で速いが全体では改善なしで既定 off)、AKS (CPLEX と比べて良好)、列生成の汎用主ヒューリスティク (GCG; 分解が要る)。CFT 型の「Lagrange + 被約費用の core」と Wedelin 型は、被覆・分割の行を検出すれば汎用化は容易だが、汎用ソルバーの既定に入っている公開の例は見つからなかった。

### Cited Findings

| 手法 | 検出に使う構造 | 汎用化の先行例 | MIPLIB・汎用ベンチでの根拠 | 既出 |
|---|---|---|---|---|
| 自動 Benders | 整数と連続の分け (連続部分が問題を独立に分解するか)。CPLEX は注釈か自動 | CPLEX 12.7〜 (Bonami・Salvagnin・Tramontani, IPCO 2020) | 分解向きの問題で既定 B&C の約 5 倍速い。改良 (数値の頑健化、一般化された上下限の行の扱い、カット LP の正規化) なしの Benders は既定 B&C より遅い — [確 (要旨)] [Optimization Online](https://optimization-online.org/2019/12/7506/) | 既出 (名前): analysis/cutsurvey_20261204/README.md・analysis/lcg_20261202/README.md |
| SCIP の Benders 枠組み | 利用者が分解を与える (GCG の検出と組む) | Maher, EJOR 290(2):479–498, 2021 | 本文未確認 — [確 (書誌)] [Optimization Online](https://optimization-online.org/2019/09/7384/) | 未出 (Maher で未確認) |
| MCF の検出とカット | 流れ保存の行・容量の行 | SCIP sepa_mcf (Achterberg・Raack 2010) | ENOMOTO の試作で多品種の網に効く | **既出**: analysis/mcf_cuts_20261028.md |
| Lagrange relax-and-cut (Lagromory) | 構造は要らない (Gomory カットを Lagrange 罰で目的へ) | SCIP 9.0 | 1000 秒以上かかる難問で速いが、易しい問題で遅く、全体の改善なし → 既定 off — [確 (要約)] [SCIP 9.0 論文](https://arxiv.org/pdf/2402.17702)・[sepa_lagromory.c](https://scipopt.org/doc/html/sepa__lagromory_8c.php) | 未出 |
| Kernel Search / AKS | 構造は要らない (LP 解と被約費用) | AKS (2017)、SCIP 10 の kernel search | AKS は CPLEX と比べて良好 [確]、SCIP 10 は数値なし・既定 off | **既出**: analysis/survey_20261202/README.md |
| 一般化 Wedelin | 0-1 行列・整数右辺の行 (被覆・分割・基数) を一般の整数計画へ | Bastert ら IJOC 2010 | 速さ・解の質で良好 (要約のみ) | 未出 |
| 列生成の主ヒューリスティク (restricted master = price-and-branch、潜り) | DW 分解 (GCG の検出) | GCG (Lübbecke・Puchert 2012)、Sadykov ら IJOC 2019 | 潜りの手法が一般化割当・cutting stock・頂点彩色で新しい基準を出し、専用ヒューリスティクスを上回ることもある — [確 (要旨)] [Sadykov ら, IJOC 31(2):251–267, 2019](https://ideas.repec.org/a/inm/orijoc/v31y2019i2p251-267.html)。restricted master を sub-MIP で解くのが price-and-branch — [確 (要約)] [Springer の頁](https://link.springer.com/10.1007/s12532-023-00240-w) | 既出 (GCG・Bergner の名前): research_notes/MIP高速化の最新論文/parallel_conflict_sym_decomp.md。DW そのものは dwscan の受け持ち |
| 変数の連関による局所探索 (Umetani) | 被覆・分割の行 (変数の共起から k 近傍グラフ) | EJOR 263(1):72–81, 2017 | 最大 257 万変数の大規模な集合分割で、当時の最新ソルバーに対して有効 — [確 (要旨)] [arXiv 1604.08448](https://arxiv.org/abs/1604.08448) | 未出 |
| ISUD | 集合分割の行 | なし (専用) | 最大 50 万変数で分枝なしの最適が多い (要旨) | 未出 |
| Rapid Branching | 集合分割・パッキング中心の大規模 LP | ZIB-Report では「交通の大規模問題の一般の B&B ヒューリスティク」と位置付け | 汎用 MIP ソルバーでの評価は見つからなかった | 未出 |

- 被約費用による変数の固定 (reduced cost fixing) は汎用ソルバーの標準。既出: analysis/lcgbb_lit_20261211/README.md・docs/improvement_history.md (reduced-cost)。CFT・AKS の「被約費用で core を選ぶ」はこれをヒューリスティクス側へ使うもの (推論)。

### Inferences
- **検出のしやすさ**: 被覆 (Σx ≥ 1)・分割 (Σx = 1)・パッキング・基数の行は、係数が全部 1 で右辺が整数の 0-1 の行として機械的に分類できる (MIPLIB の頁も rail01 を「Set partitioning 14,412、Cardinality 10,305、Aggregations 20,791」と自動で分類している [確] [MIPLIB rail01](https://miplib.zib.de/instance_details_rail01.html))。CFT・Wedelin・Umetani の手法は、この分類の行が全体の大半を占める問題を対象にすれば、そのまま汎用化できる。
- 流れ保存・big-M 固定費用は検出法が確立 (MCF separator、VUB の行) しているが、それを使う dual ascent を汎用ソルバーに入れた公開例は見つからなかった。Benders は CPLEX が汎用化済みだが、「分解向きでない問題では既定 B&C より悪い」ため、適用の判定 (連続部分が大きく、ブロックに分かれる) が肝心。
- Lagromory の経験 (難問だけ効いて全体は改善なし) から、Lagrange 系を入れるなら「LP が重い巨大問題でだけ回す」ような門番が要る。

### Gaps
- CPLEX の自動 Benders の詳しい数字 (問題数・幾何平均) は PDF (www.dei.unipd.it) が読めず未確認。
- 一般化 Wedelin・AKS の MIPLIB での問題ごとの結果、rail 系を含むかは未確認。
- 「big-M 固定費用の行から dual ascent を自動で組む」汎用の先行例は見つからなかった (存在しない、と断言はできない)。

---

## 問 3: ENOMOTO の rail01/rail02 と大きな被覆・分割の MIP に最も効きそうなものはどれか

### Takeaway
**rail01・rail02 は集合被覆ではない**。線路割当 (arc coupling) の問題で、行は集合分割・基数・集約 (等式) が大半、全変数 0-1。そのため CFT 型の被覆ヒューリスティク (被覆の行を Lagrange 緩和し貪欲に被覆) はそのままでは使えない。最も見込みがあるのは、(1) 根の LP を待たない Lagrange/罰の重みの主解探し (Wedelin 型・FJ の強化。CP-SAT が LP なしで 13 秒・37 秒で解を出している事実と合う)、(2) 根の LP の後に被約費用で core を切って sub-MIP を解く (CFT の core・AKS、カットなし)、(3) Rapid Branching 型の「多数を一度に固定する潜り」。Benders・dual ascent・MCF は rail には効かない。

### Cited Findings
- rail01: 46,843 行・117,527 列 (全部 0-1)・非零 392,086。行の分類は集約 20,791・集合分割 14,412・基数 10,305・パッキング 1,321・ナップサック 12、**集合被覆 0**。線路割当を arc coupling で表した問題 (Borndörfer & Schlechte 2007)。MIPLIB の状態は easy、最良値 −70.56996 — [確] [MIPLIB rail01](https://miplib.zib.de/instance_details_rail01.html)
- rail02: 95,791 行・270,869 列 (全部 0-1)・非零 756,228。集約 39,086・集合分割 31,181・基数 22,819・パッキング 2,700。easy、最良値 −200.4499077 — [確] [MIPLIB rail02](https://miplib.zib.de/instance_details_rail02.html)
- 既出の ENOMOTO 側の診断 (**既出**: analysis/nosol_20261205/README.md):
  - rail01/02 は「根の解探しが時間に負ける大きい問題 (型 B)」。rail02 は根の LP 96 秒 + カット 209 秒、rail01 はカット 248 秒。木は 4 ノード。
  - rail02 では vector length diving・coefficient diving・local search・repair が ROOTCAP の予算で回っていない。
  - 「行はほとんど等式 (rail01: E 45509・L 1334)。集合被覆ではないので自明な解は無い」と既に記録あり。
  - CP-SAT は LP なしで 60 秒のうちに rail01 (13 秒)・rail02 (37 秒) に解を出す。
  - 推奨の一番手は「根の LP・カットを待たずに FJ/Local-MIP を別スレッドで回す」。
- 既出: analysis/core_20261202/README.md — CP-SAT の core 作業者を外して max_lp を入れると良かった問題の多くは集合分割・被覆系 (air03・air05・nw04・rail01・rail02・sp97ar・sp98ar・fast0507 など)。
- 既出: analysis/drcr_20261110.md — 畳んだ LP で rail02 が 101 秒 → 時間切れ (列 270,869 → 237,904)。
- Rapid Branching は rail01/02 の出どころの研究室が線路割当のために作った手法 — [確] [ATMOS 2010](https://drops.dagstuhl.de/entities/document/10.4230/OASIcs.ATMOS.2010.13)・[MIPLIB rail01](https://miplib.zib.de/instance_details_rail01.html)
- 一般化 Wedelin は LP 緩和を要らない — [確 (要約)] 上記 B。
- Umetani の局所探索は 257 万変数の集合分割で有効 — [確 (要旨)] [arXiv 1604.08448](https://arxiv.org/abs/1604.08448)

### ENOMOTO への有望度 (推論。★3 段階)

| 手法 | rail01/02 | 大きな被覆 (rail4284・fast0507 型) | 大きな分割 (air・sp9x・nw04 型) | 他の難問 (splice1k1・brazil3・puriri) | 作る量 | 理由 |
|---|---|---|---|---|---|---|
| Wedelin 型の Lagrange 主解探し (LP 前・LP と並行) | ★★★ | ★★★ | ★★★ | ★ (構造次第) | 中 | 分割・基数・集約の等式もそのまま乗数で扱える。FJ の重みの更新を「行ごとの乗数 + 被約費用の符号で 0/1 を決める」形に寄せる差分で済む可能性。CP-SAT が LP なしで解ける事実と整合 |
| 被約費用の core + sub-MIP (CFT の core・AKS・SCIP 10 kernel search) | ★★ | ★★★ | ★★ | ★★ | 小〜中 | 根の LP の後なら被約費用はある。rail02 では根の LP に 96 秒かかるので、カットを飛ばして core の sub-MIP に回す判定と組む必要。既出の RINS/RENS と近いが、「LP 値でなく被約費用で絞る」点と「bucket で育てる」点が違う |
| Rapid Branching 型の潜り (摂動 + 集合単位の一括固定) | ★★ | ★ | ★★ | ★ | 中 | 出どころが同じ問題族。ROOTCAP で潜りが飛ばされている rail02 には、少ない LP 回数で深く潜れる方式が合う。細部は本文未確認 |
| Umetani の変数連関 4-flip 局所探索 | ★★ | ★★★ | ★★★ | ★ | 中 | Local-MIP の近傍を「同じ行に出る変数の対」に絞る形で入れられる。Local-MIP の改良として小さく試せる |
| ISUD (整数単体法) | ★ | − | ★★ | − | 大 | 集合分割専用。rail は集約・基数の行が多く、そのままは使えない |
| Volume 法で根の LP を近似 | ★★ | ★★ | ★★ | ★ | 中 | 根の LP の 96 秒を減らす筋だが、双対の近似で主の基底が無い。既存の内点法・EFFFIX の改善 (nosol の推奨 6) と競合 |
| 自動 Benders | − | − | − | ★ (連続部分が大きい問題だけ) | 大 | rail は全部 0-1 で無関係 |
| Dual ascent (施設配置・ネットワーク設計) | − | − | − | ★ | 大 | 固定費用ネットワーク・施設配置が明確な問題でだけ。汎用の先行例なし |
| MCF の検出 (既出・試作済み) | − | − | − | ★ | 済 | 多品種の網でだけ効く (mcf_cuts_20261028) |

### Inferences
- rail01/02 の第一の壁は「LP が重く、解探しの時間が残らない」こと (nosol_20261205)。したがって効くのは LP に頼らない主解探しで、Wedelin 型 (乗数で 0/1 を決め、収束しない行を摂動で押し出す) は、集合分割と基数の等式が大半の rail に構造が一番合う。FJ は既に「LP-free Lagrangian」なので、別物を作るより FJ の重み更新・解の組み立てを Wedelin 寄りにする差分で試すのが安い。
- 第二の候補は、根の LP が解けた時点で (カットの前に) 被約費用の core で sub-MIP を回すこと。CFT の経験 (大規模な被覆で核だけで最良解が出る) が分割にも成り立つかは未確認。
- splice1k1・brazil3・neos-3216931-puriri の構造 (行の分類) はこの調べでは確かめていない。MIPLIB の頁の行の分類を見て、被覆・分割が大半なら上の表の「大きな分割」の列、固定費用・流れなら Benders・MCF の行、を当てはめるのが筋。

### Gaps
- splice1k1・brazil3・neos-3216931-puriri の行の分類・出どころは今回読んでいない (ギャップの原因が下界か上界かも未確認)。
- Wedelin 型・Umetani 型・Rapid Branching が rail01/02 そのものに解を出せるかの文献の数字は見つからなかった。最も早い確かめは、FJ の重みの更新を Wedelin 寄りに変えた試作を rail01/02 で 60 秒回すこと (CP-SAT の 13 秒・37 秒が目安)。
- rail03 (hard、約 75.9 万変数) は MIPLIB の頁で「似た問題」とされている — [確] [MIPLIB rail01](https://miplib.zib.de/instance_details_rail01.html)。ENOMOTO の対象かは未確認。
