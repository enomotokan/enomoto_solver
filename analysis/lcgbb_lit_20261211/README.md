# LCG と分枝限定の融合の先行研究 (2026-12-11)

論文の計画の材料として、HEAD5 が頼んだ文献の調べの報告をそのまま残す (利用者の指示)。
外のサイトからは読むだけにし、何も送っていない。

- 目的: ENOMOTO の「LP ベースの分枝限定に、完全な LCG を全段で常駐・並走させる」構成について、先行研究と新しさを確かめる。
- 要点:
  - 一番近いのは Rapid Learning (Berthold ら 2010・2019)、CP-SAT (Perron ら 2023)、Lazy Linear Generation (Baauw ら CP 2025)。
  - 新しさとして一番主張しやすいのは、ノードの閉じの手柄の数え方 (r3・印・待ちの倍々) と、それに基づく時間配分。
  - 新しさは「我々の知る限り」と限定して書く。

**確認方法の表記**
- **[確]**:一次情報で確認した。出版社・arXiv・dblp・ZIB 報告などの書誌情報に加え、要旨または本文を見ている。
- **[書]**:書誌情報と要旨の断片だけで確認した。本文は読めていない。
- **[未]**:確認できなかった。調べた者の記憶に頼っている部分を含む。

**読めなかったサイト**
- 次のホストはこのセッションのネットワーク設定で遮断されていた:drops.dagstuhl.de、developers.google.com、d-krupke.github.io、opus4.kobv.de、egon.cheme.cmu.edu。
- CP-SAT の内部構成は、主に検索結果の要旨と二次資料で確かめるしかなかった。
- 本文まで読んだのは次の3本だけ:arXiv 1611.07887、1902.02587、2410.15110。いずれも PDF を取得して本文を確認した。

---

## 1. LCG の基礎
- **Ohrimenko, Stuckey, Codish** "Propagation via lazy clause generation", *Constraints* 14(3):357–391, 2009. https://doi.org/10.1007/s10601-008-9064-x [確]
  - 伝播器(propagator)を「遅延的な節生成器」とみなし、SAT ソルバの中で有限領域伝播を行う。
  - 前身は CP 2007, LNCS 4741:544–558 の "Propagation = Lazy Clause Generation"。
- **Feydy & Stuckey** "Lazy clause generation reengineered", CP 2009, LNCS 5732:352–366. https://doi.org/10.1007/978-3-642-04244-7_29 [確]
  - 逆に、有限領域ソルバの中に SAT ソルバを埋め込む構成にした。
- **Stuckey** "Lazy Clause Generation: Combining the Power of SAT and CP (and MIP?) Solving", CPAIOR 2010 招待講演, LNCS 6140:5–9. https://doi.org/10.1007/978-3-642-13520-0_3 [書]
  - 要旨で MIP の取り込みを論点として挙げている。**本稿にとって最も近い「問題提起」**と言える。
- **Chuffed**:G. Chu の博士論文(University of Melbourne, 2011)と IJCAI 2013 の拡張要旨 "Improving Combinatorial Optimization"(https://www.ijcai.org/Abstract/13/468)[書]。ソフトウェアは https://github.com/chuffed/chuffed [確]。
- **Chu, Garcia de la Banda, Mears, Stuckey** "Symmetries, almost symmetries, and lazy clause generation", *Constraints* 19(4):434–462, 2014. https://doi.org/10.1007/s10601-014-9163-9 [書]
  - SBDS-1UIP を提案。対称性の扱いとノーグッドの妥当性の関係を論じており、§6 の文脈で引用すべき。

## 2. LCG と LP/MIP のハイブリッド
- **Perron, Didier, Gay** "The CP-SAT-LP Solver"(CP 2023 招待講演), LIPIcs 280, 3:1–3:2. https://doi.org/10.4230/LIPIcs.CP.2023.3 [書]
  - 要旨の主張:「LCG の上に構築した純整数の CP ソルバで、Chuffed から着想を得た」。
  - Chuffed からの改良点は2つ。(i) SAT エンジンと並行して単体法を使う、(ii) 多様なワーカーのポートフォリオで探索する。
  - さらに presolve、dual reduction、カット、reduced cost fixing といった MIP 技術を統合し、job-shop と RCPSP で成果を上げた。
  - 2〜2ページの要旨しかなく、**CP-SAT の詳細なアーキテクチャ論文は見つからなかった [未]**。引用方法は Google の "How to cite" ページの指定に従うべき(ページ自体は取得できていない)。
- **CP-SAT の細部(二次情報)**
  - LP は「高コストな伝播器」として扱われる。LP 不可能のときは双対レイを乗数にして説明を作り、目的下界と reduced cost fixing の結果も節の説明つきで返す。出典は Perron & Furnon のスライドと CP-SAT Primer [二次・未検証]。
  - ワーカー間で共有されるのは、最良解・最良境界・一部の学習情報 [二次]。
  - Feasibility Jump のワーカーが存在することは公式 API 文書のパラメータ説明で確認した [確]。
  - 共有木(`SharedTreeManager`)は OR-Tools v9.14 の C++ 文書で存在だけ確認した [書]。
  - **Luteberget & Sartor** "Feasibility Jump: an LP-free Lagrangian MIP heuristic", *Math. Prog. Comp.* 15(2):365–388, 2023. https://doi.org/10.1007/s12532-023-00234-8 [確]
- **LCG に LP を組み込んだ Gange/Stuckey の論文は見つからなかった [未]。** 存在すると書かないこと。
- **Rapid Learning(最重要の先行研究)**
  - **Berthold, Feydy, Stuckey** "Rapid learning for binary programs", CPAIOR 2010, LNCS 6140:51–55. https://doi.org/10.1007/978-3-642-13520-0_8 [書]
  - **Berthold, Stuckey, Witzig** "Local Rapid Learning for Integer Programs", CPAIOR 2019, LNCS 11494:67–83. https://doi.org/10.1007/978-3-030-19212-9_5 / arXiv:1902.02587 [確・本文]
  - 仕組み:SCIP の子インスタンスで LP を無効にし、深さ優先・inference branching・1-UIP の CP 探索を行う。
  - B&B へ返すもの:競合制約、大域境界、解、分枝統計、「完全に解けた」という通知。
  - 局所ノードで実行すると、競合は「局所的にのみ有効」。前提(assumption)による大域化は今後の課題とされている。
  - 実行頻度は深さに対して指数的に減らし、実行するかどうかは6つの基準で判定する。
  - **本研究の「LCG → 木」方向(節、解、部分木閉鎖の通知)の直接の祖先にあたる。** ただし同期的な補助ルーチンであり、並列実行や成果比による時間配分はない。
- **Achterberg** "SCIP: solving constraint integer programs", *Math. Prog. Comp.* 1(1):1–41, 2009. https://doi.org/10.1007/s12532-008-0001-1 [書]
  - CP・SAT・MIP を一つの B&B に統合した CIP 枠組み。博士論文 "Constraint Integer Programming"(TU Berlin, 2007)も同系統 [書]。
- **CP-SAT との違い(本稿の主張点)**
  - CP-SAT:LCG/CDCL 探索が主エンジンで、LP はその中の伝播器。説明が必須なので、LP の結論はすべて節の説明に変換される。並列性は主に「異種ワーカーのポートフォリオ+解・境界・一部学習の共有」。
  - 本研究:LP ベース B&B が主エンジンで、完全な LCG を別エンジンとして並走または時分割で動かす。両方向で知識を交換し、資源配分を閉鎖の貢献度に基づいて適応させる。
  - CP-SAT は「LP 付き LCG」、本研究は「LCG 付き B&B」と言える。これは Rapid Learning を常時実行の対等なエンジンに拡張したものとも位置づけられる。

## 3. MIP における競合解析
- **Davey, Boland, Stuckey** "Efficient intelligent backtracking using linear programming", *INFORMS J. Comput.* 14(4):373–386, 2002. https://doi.org/10.1287/ijoc.14.4.373.2823 [書]
  - LP ベース B&B の中で、双対極方向(dual extreme ray)を使ってインテリジェント・バックトラッキングを行う。
- **Achterberg** "Conflict analysis in mixed integer programming", *Discrete Optimization* 4(1):4–20, 2007. https://doi.org/10.1016/j.disopt.2006.10.006 [確]
  - SAT 型の競合グラフ解析を、伝播による矛盾、LP 不可能、目的値超過(bound-exceeding)の LP に拡張した。
- **Sandholm & Shields** "Nogood learning for mixed integer programming", Workshop on Hybrid Methods and Branching Rules in Combinatorial Optimization, Montréal, 2006 [書:他論文の参考文献欄でのみ確認。本文は未確認]。
- **Witzig, Berthold, Heinz**
  - "Experiments with conflict analysis in mixed integer programming", CPAIOR 2017, LNCS 10335:211–222. https://doi.org/10.1007/978-3-319-59776-8_17 / arXiv:1611.07887 [確・本文]
  - "Computational aspects of infeasibility analysis in mixed integer programming", *Math. Prog. Comp.* 13(4):753–785, 2021. https://doi.org/10.1007/s12532-021-00202-0 [確]
  - 内容:dual proof(Farkas の証明行)解析、競合グラフ解析との併用、競合プール。
- **Witzig & Gleixner** "Conflict-driven heuristics for mixed integer programming", *INFORMS J. Comput.* 33(2):706–720, 2021. https://doi.org/10.1287/ijoc.2020.0973 [確]
- **Mexi, Serrano, Berthold, Gleixner, Nordström** "Cut-based conflict analysis in mixed integer programming", *INFORMS J. Comput.*, DOI 10.1287/ijoc.2024.0999 / arXiv:2410.15110 [確]
  - MIR に基づく競合解析で、MIPLIB 2017 で SCIP の既定性能を改善した。SCIP 10 に搭載されている [書]。
- **HiGHS**:学術論文は見つからなかった [未]。ソース上は `HighsConflictPool` と、証明行(proofinds/proofvals)からの `conflictAnalysis` が実装されていることを確認した [確:GitHub の ERGO-Code/HiGHS `highs/mip/HighsConflictPool.h` と `HighsDomain.h`]。

## 4. 線形制約の学習(cutting planes 推論)
- **Elffers & Nordström** "Divide and conquer: Towards faster pseudo-Boolean solving", IJCAI 2018, pp.1291–1299. https://doi.org/10.24963/ijcai.2018/180 [確]
  - RoundingSat。競合解析で saturation の代わりに division を使う。
- **Devriendt, Gleixner, Nordström** "Learn to relax: Integrating 0-1 ILP with pseudo-Boolean conflict-driven search", *Constraints* 26:26–55, 2021. https://doi.org/10.1007/s10601-020-09318-x [確]
  - PB の CDCL の中で LP 求解とカットを交互に行う。PB 主体の「逆向きハイブリッド」で、本研究との対比に必須。
- **Mexi, Berthold, Gleixner, Nordström** "Improving conflict analysis in MIP solvers by pseudo-Boolean reasoning", CP 2023, LIPIcs 280 / arXiv:2307.14166 [確]
- **Nieuwenhuis, Oliveras, Rodríguez-Carbonell** "IntSat: Integer linear programming by conflict-driven constraint-learning", arXiv:2402.15522, 2024 [確]。CP 2014 版もある。
- **Baauw, Flippo, Demirović** "Conflict analysis based on cutting-planes for constraint programming"(Lazy Linear Generation), CP 2025, LIPIcs 340, 4:1–4:19. https://doi.org/10.4230/LIPIcs.CP.2025.4 [書]
  - LCG ソルバで線形の説明と cutting planes 型の競合解析を行い、失敗時は LCG にフォールバックする。
  - **本研究の「LCG が線形制約を学ぶ」部分の最も近い先行研究。必ず引用すること。**
- **Mexi ほか** "State-of-the-art methods for pseudo-Boolean solving with SCIP", arXiv:2501.03390, 2025 [確]

## 5. 並列ポートフォリオ/協調と、異種要素間の時間配分
- **UG / ParaSCIP / FiberSCIP**:racing ramp-up(異なる設定で根を競争させる)。SCIP Opt. Suite 8.0 の報告 arXiv:2112.08872 に記載がある [書]。
  - 見つかった資料では、異種ソルバ間の racing は確認できなかった [未]。
- **Gottwald, Maher, Shinano** "Distributed domain propagation", SEA 2017, LIPIcs 75, 6:1–6:11. https://doi.org/10.4230/LIPIcs.SEA.2017.6 [書]
  - 並行(concurrent)MIP ソルバ間で大域境界を共有する。本研究の「木 → LCG の大域境界」共有の先行例。
- **Amadini, Gabbrielli, Mauro** "A multicore tool for constraint solving"(sunny-cp2), IJCAI 2015 / arXiv:1502.03986 [確]
  - CP ソルバのポートフォリオで目的境界を共有する(bound-and-restart)。
- **適応的な時間配分**
  - **Hendel** "Adaptive large neighborhood search for MIP", *Math. Prog. Comp.* 14(2):185–221, 2022. https://doi.org/10.1007/s12532-021-00209-7 [確]:多腕バンディットで LNS を選択する。
  - **Khalil ほか** "Learning to run heuristics in tree search", IJCAI 2017, pp.659–666 [確]
  - **Chmiela ほか** "Learning to schedule heuristics in branch and bound", NeurIPS 2021 [確]
  - これらの評価対象は主に**主ヒューリスティクス(解の発見)**。**ノード閉鎖という双対側の成果を、別エンジンにどう帰属させるか(credit attribution)を扱った文献は見つからなかった [未:探索範囲内では不在]。**
- **進捗指標**:**Hendel, Anderson, Le Bodic, Pfetsch** "Estimating the size of branch-and-bound trees", *INFORMS J. Comput.* 34(2):934–952, 2022. https://doi.org/10.1287/ijoc.2021.1103 [書]
  - 進捗指標として「tree weight」を論じている。定義が Σ2^{-depth} であることは本文で確認していない [未]。
  - 本研究の 0.5^depth 指標は、この論文を引いて「既存の tree weight の利用」と位置づけるのが安全。

## 6. 学習情報の有効範囲(スコープ)の明示
- **SCIP は打ち切り値に依存する競合を扱っている [確・本文]**
  - Witzig ら(CPAIOR 2017, arXiv:1611.07887 §3)の記述:「目的カットオフを含む不可能性証明から得た競合は、以前の最良解に依存する」。そこで生成時の目的値を保存し、新しい暫定解との差が5%を超えたら削除する。
  - SCIP の conflictstore には、カットオフ依存の dual proof を管理するフィールド(更新フラグ、生成時の primal bound)と、「与えられた値より大きいカットオフに依存する競合を削除する」関数がある [書:SCIP の doxygen 文書]。
  - したがって **Below(U) 型のタグ付け自体は既知(暗黙的)** と見るべき。
- **Rapid Learning の論文も同じ問題を認識している [確]**
  - 子インスタンスにはカットオフ制約が含まれうるので、得られる競合は暗黙に Below(U) になる。
  - 局所ノードで得た競合は「局所的にのみ有効」と明記している。
- **対称性との両立**
  - SCIP は再始動後に orbital fixing を無効にするか、対称性を再計算する [書:SCIP 文書]。
  - van Doornmalen & Hojny "A unified framework for symmetry handling", arXiv:2211.01295 [書]
  - Chu ら 2014(§1)
- **証明ロギング**
  - **Bogaerts, Gocht, McCreesh, Nordström** "Certified dominance and symmetry breaking for combinatorial optimisation", *JAIR* 77:1539–1589, 2023。AAAI 2022 版もある。arXiv:2203.12275 [確]
    - VeriPB の dominance 規則と目的改善規則は、「最適解を少なくとも一つ保存する」推論を形式化している。
    - **本研究の「対称性依存」「優越依存」タグの理論的裏付けとして引用すべき。**
  - **Gocht, McCreesh, Nordström** "An auditable constraint programming solver", CP 2022, LIPIcs 235, 25:1–25:18. https://doi.org/10.4230/LIPIcs.CP.2022.25 [確]
  - **Cheung, Gleixner, Steffy** "Verifying integer programming results", IPCO 2017, LNCS 10328:148–160 / arXiv:1611.08832 [確](VIPR)
- **見つからなかったもの [未]**:Global / Below(U) / 対称性依存 / 優越依存を**一つの型体系として明示し、スレッド・再始動・presolve をまたいで安全に共有する**ための知識ストアを記述した文献。

## 7. 総合評価
**既知の要素(新規性を主張してはいけない)**
- LCG そのもの。
- LP 付き LCG(CP-SAT)。
- MIP 内での競合解析と dual proof の学習(Achterberg、Witzig ら)。
- MIR や division による線形制約の学習(RoundingSat、Mexi ら、LLG)。
- B&B 内で CP 探索を動かして節・境界・解を回収すること(Rapid Learning、Local Rapid Learning)。
- 並行ソルバ間での大域境界や目的境界の共有。
- カットオフに依存する競合を目的値つきで管理すること(SCIP)。
- バンディットによる LNS やヒューリスティクスのスケジューリング。

**新規性として主張しやすい点(調査範囲で直接の先行例が見つからなかったもの)**
1. **B&B を主エンジンとし、完全な LCG エンジンを全工程で常駐・並走させる構成**:presolve・根・木探索の全段階で、専用スレッドまたは時分割で動かし、知識を双方向に継続して交換する。
   - Rapid Learning は同期的・限定的な呼び出しで、CP-SAT はエンジンの主従が逆。この2つと明確に対比できる。
2. **ノード閉鎖の帰属ルール**:LCG 由来の節が矛盾に関与した場合、または LCG で締めた境界が LP で「効いている」場合に LCG の貢献とする。後者は、非ゼロの reduced cost で binding している、または非ゼロの Farkas 乗数を持つことで判定し、行伝播を通じて taint ビットを伝える。
   - この帰属に基づく「成果/労力」での時間配分と、指数バックオフによる再測定も含む。**最も独自性が高いと見られる。**
3. **知識の有効範囲を一般化したストア**:Global / Below(U) / 対称性依存 / 優越依存を明示的な型にし、並列・再始動・presolve/対称性処理をまたいで安全に共有する。
   - Below(U) 部分は SCIP に先例があるので、「先行例の一般化・体系化」として主張するのが妥当。
4. LP probing の証明行を LCG に供給すること。dual proof を LCG 側の制約として使う例は見つからなかった。ただし CP-SAT が内部で類似のことをしている可能性があり [未]、新規性を強く主張しないこと。

**必ず引用して対比すべき文献**
- Ohrimenko+ 2009、Feydy & Stuckey 2009、Stuckey 2010
- Perron+ 2023(CP-SAT)
- Berthold+ 2010 と 2019(Rapid Learning)
- Achterberg 2007、Witzig+ 2017 と 2021
- Mexi+ 2023 と 2024、Elffers & Nordström 2018、Devriendt+ 2021、Baauw+ 2025
- Gottwald+ 2017、Hendel 2022、Hendel+ 2022
- Bogaerts+ 2023

**注意点**
- 「調査範囲で見つからなかった」ことは、「存在しない」ことを意味しない。特に次の3点は商用・非公開のため検証できていない:CP-SAT の実装の細部、商用ソルバ(Gurobi / Xpress / CPLEX)の内部、HiGHS の非公開文書。
- 新規性の主張は「我々の知る限り」という限定つきにすること。
- 投稿前に Google Scholar で次の語の組み合わせを再検索することを推奨する:"lazy clause generation" と "branch-and-bound" と "parallel"、および "conflict credit" / "node closure attribution"。
