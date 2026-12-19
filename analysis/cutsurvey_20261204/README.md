# 強いカットの作り方の調べ (2026-12-04)

親 (HEAD5) の依頼 (利用者の依頼、承認済み)。

1. 今の手持ちのカットを整理する。
2. 強いカットの作り方の論文を調べる。
3. このソルバーに役立ちそうな案を、見込みの高い順に 3〜5 個出す。特に、analysis/gap_others_20261203 の 3.3 節の型 (小さい混合の問題で下界が上がらない) に効きそうなものを優先する。

計測はしていない (読むことと文献だけ)。

**書誌の確かめの印**

| 印 | 意味 |
|---|---|
| ◎ | arXiv か Optimization Online (OO) で、原文 (PDF か要旨の頁) を取得して確かめた |
| △ | 原文には届かなかった。検索に出た出版社の頁・DOI・リポジトリの記録どうしが一致しただけ。このセッションの網からは、出版社・ZIB・著者の頁・Crossref・dblp に届かなかった |
| ✕ | 確かめられなかった |

外のサイトは取ってきただけで、何も送っていない。

## 1. 手持ち (2026-12-04 の先端、c9896370c 以降)

### 1.1 既定で動く分離器

本体は `Solver::separate` (src/mip/separation.rs)。カットはすべて**大域の境界**で作り、木全体で成り立つ。**局所カットは作らない。**

**どの材料にも共通の作り方: `generate_cuts` (cuts.rs)**

- 置き換え:
  - 整数列は、近い方の境界で補変数にする。
  - 連続列は、単純な上下限と VUB/VLB のうち余裕の小さい方で置き換える。`VB_RELAX` (既定) は、単純な境界では項が捨てられる向きなら VB を優先する。
- **CMIR**:
  - δ の候補は、整数項の係数 (最大 8 個) とその 1/2・1/4・1/8、連続分数の δ (`CMIRDELTA=n`)。
  - 効き目が最大の δ を取り、補変数化の向きを貪欲に反転する (最大 50 項)。
- **拡張被覆**: 連続項がない行だけ。
- **lifted simple generalized flow cover**: SCIP の移植。連続項がある行だけ。
- 1 本の集約行からは、向きごとに最大 3 本を残す (`GEN_TOP3`)。

| 分離器 | 材料 | 根 / 木 |
|---|---|---|
| 元の行 | 元の行の両側 → `generate_cuts` | 両方 |
| 経路集約 (HiGHS の移植) | 効いている行と等式 (`PATHH_SLACK` ですき間のある行も) を、境界から遠い連続列を消しながら最大 6 段 | 根 (木は固定費用網型だけ) |
| 経路集約 (Marchand–Wolsey 型) | 元の行を始点に、最大 6 段・行長 500・始点 1000 本 | 根 (木は固定費用網型だけ) |
| tableau 行 (GMI 相当) | 分数の整数列の単体表の行を集約行として `generate_cuts` に渡す (独立の GMI の式はない)。根 200+ 行、ノード 50 行 | 両方 |
| implied bound | プロービングの含意を x ≤ u − (u − b)y の形にする。選択を通さず全部入れる | 根 |
| clique (+ 延長) | 衝突グラフ。1 ラウンドの本数は根の点数のシグモイドで決める | 根 |
| MCF (SCIP `sepa_mcf` の移植) | 網を検出し、cut-set を集約して `generate_cuts`。固定費用網型でない問題だけ | 根 |
| MUSHAGG cover | 等号の行 2 本を足して一般整数列を消し、VB の被覆を作る (mod-k の代用) | 根 |
| 最適面の頂点・MPSEP | 双対退化のとき、最適面の別の頂点や別の最適基底でも分離する | 根 |
| 双対証明の CMIR | 実行不能・打ち切りのノードの双対証明を CMIR で強める | 木 |
| SMS の位置の行 | 単一機械の big-M の対から、前処理の後に行として足す (2026-12-03 に既定化) | 前処理 |

### 1.2 既定オフ・不採用 (記録のあるもの)

| 試作 | 結果 | 記録 |
|---|---|---|
| zero-half (`NO_ZEROHALF=0`) | 得と害が問題ごとに分かれた。根で試して選ぶ `ZH_TRIAL` も +3.5% | cand1108zd、gap3_zhtrial_20261109 |
| lifted cover (HiGHS 移植) | 40 問で 18 → 16 問、SGM +3.0% | cutmix_20261111 |
| `CMIR_SEARCH` (δ の局所探索) | 悪い | — |
| `CMIRGEN=d` | nw04 が 1.69 倍遅い | cmirgen_20261122 |
| `AGGRSEL`・`SCIPAGG`・`PATH_FRACSTART` (集約の選び方) | どれも閉じた | aggrsel_20261121、cutgap_20261123、fracstart_20261130 |
| `SNFMODK` | 58 問 +2.3% | snfmodk_20261107 |
| `HNFCUT` | 当たる問題が少ない | hnfcut_20261107 |
| `MODKVB` | 削除済み | modkvb_20261107 |
| `INTVUB`・`VB_IMPL` | VB_IMPL は M で +10% | intvub_20261106、vbimpl_20261122 |
| `CONFCUT`・`CUTCONF` | 中立 | confcut_20261124、cutconf_20261110 |
| `OBJSTEPCUT` | 中立 | objstepcut_20261122 |
| `FACECUT` | 50 問中 38 問で伸び 0 | sepeff_20261120 |
| `SEPLEARN` | 削除済み | seplearn_20261108 |
| `ROOTSTOP` など根の止め方 | どれも閉じた | rootstop_20261121 |
| `NODE_CUT_ADAPT` | 40 問で悪い | — |
| `SMS=q・t` | p に足しても揺れの範囲 | deep_murg_20261203 |

### 1.3 選び方・ループ・木

**点数と選択**
- 点数 = 効き目 + 0.1·目的との平行度 + 0.1·整数列の割合。
- 点数の降順に採る。最良の 0.5 倍未満は捨て、採ったものと |cos| > 0.3 (良いものは 0.7) なら捨てる。
- `CUTSEL_PROBE=rate`: 最初の根で、既定 (50 本) と HiGHS 流の POOL (1000 本) を 6 ラウンドずつ回して比べ、伸びの大きい方を使う。

**根のループ**
- 1 ラウンド 50 本。動かなければ行数まで広げる。
- 25 ラウンド・時間の上限の 10%。
- 停滞の数え (相対 1e-4) が 10 に達したら止める。

**木の中の分離**
- 待ち行列から取り出したノードだけで分離する。深さ % 10 == 0、効いた割合の EMA ≥ 0.2、または 10 ノードに 1 回。
- 最大 5 ラウンド・1 ラウンド 20 本。
- 回るのは、元の行・tableau 50 行・プールだけ。経路集約・implied bound・clique・MCF は回らない (経路集約は固定費用網型だけ)。

**プール**
- 選択で落ちた候補を入れる (tableau の候補は除く)。
- 年齢で捨てる。ノードでは破れたものを 10 本戻す。スレッド間で共有する。

**コメントと既定の食い違い**: 次の 3 つはコメントに「試作」とあるが、実際には `env_def!` で既定オンになっている。
- `ENOMOTO_MIP_MPSEP` (既定 `oqmgs`)
- `ENOMOTO_MIP_NODE_CUT_MAXLEN` (既定 `1`)
- `ENOMOTO_MIP_POOL_TAB` (既定 `x`)

### 1.4 3.3 節の問題の既存の記録

| 型 | 問題 | 記録 |
|---|---|---|
| ナップサック等式・離接で上がらない | mad・markshare2・CMS750_4・neos-2657525-crna | 1 列の離接で上がる幅 A < 0.1% (disj_20261119)。HiGHS も動かない (pool_bound3_20261104) |
| 根で停滞する一般整数 | gen-ip002 | 根の伸びは 100% tableau 由来。stall で止まり、残りギャップ 95%。延ばしても −4837.48 → −4837.22 だけ (gainstall_20261122) |
| 根のラウンドの上限で止まる (長く回せば根は上がる) | milo-v12-6-r2-40-1 (69.7 → 85.7%)・50v-10 (74.6 → 82.1%)・neos-4954672-berkel (34.1 → 55.9%)・lotsize (89.6 → 91.9%)・uct-subprob (19.6 → 25.2%) | 長く回す設定は P では損で閉じた (rootstop_20261121/cmp_root.md) |
| 木の置き去り型 | icir97_tension | A = 5.1% (disj)。下界停滞の主因は木 (pool_bound3) |
| 目的の格子 | csched007 | 309.53 → 310 の切り上げ (objint_20261112) |
| 記録なし | sct2 | カットの記録はなく、木の進め方の差として記録されている |
| 決め手が見つかった | neos-3046615-murg | 構造の行 (SMS=p) が決め手で、既定化した |

## 2. 論文 (要約)

数字は、原文で確かめた (◎) ものを主に載せた。

### 2.1 集約と丸め

- **Marchand & Wolsey, "Aggregation and Mixed Integer Rounding to Solve MIPs", Oper. Res. 49(3):363–371, 2001. DOI 10.1287/opre.49.3.363.11211 (△)**
  - VUB/VLB の置き換えの後、連続変数の残りの大きい行を貪欲に足して集約し、δ の候補 (係数とその 1/2・1/4・1/8) で c-MIR を作る。当方の経路集約と `generate_cuts` がこの形。
- **Achterberg, 博士論文 "Constraint Integer Programming", TU Berlin, 2007 (△)・Wolter, Diplomarbeit, TU Berlin, 2006 (△)**
  - SCIP の c-MIR・flow cover・implied bound・knapsack cover・zero-half の実装と、外したときの比べ。数字は取得できなかった。
- **Xu, Mexi, Bestuzheva, "Sparsity-driven Aggregation of Mixed Integer Programs", arXiv:2502.01192, 2025 (◎)**
  - 集約を「境界に乗っていない連続変数 (bad column) を消す ℓ0 最小化」と書き、lasso と重みの付け直しで解く。従来の貪欲法は、その前向き選択に当たる。
  - SCIP・MIPLIB 2017 (1200 件) での報告:
    - 解けた数 714 → 716。
    - 100 秒以上の問題で、時間 0.95 倍・ノード 0.91 倍。100 秒未満では 1.18 倍 (遅い)。
    - 集約行に残る bad column は平均 2.45 → 0.37 本。
- **Fukasawa & Goycoolea, Math. Prog. 128:19–41, 2011. DOI 10.1007/s10107-009-0284-7 (△)・Avella, Boccia, Vasilyev, INFORMS JoC 24(1), 2012 (OO 要旨 ◎)**
  - 1 行の混合ナップサックの厳密分離。ナップサックカットで上がる分の 87% 以上を MIR だけで得られる (要旨の孫引き)。
  - **1 行から作るカットは MIR でほぼ十分**。上積みは一部の難しい問題に限る。

### 2.2 split・閉包・複数基底

- **Dash, Günlük, Lodi, "MIR Closures of Polyhedral Sets" (OO 2007/03 の IBM 報告 ◎。Math. Prog. 121, 2010 は ✕)**
  - MIR 閉包 (= split 閉包) の上での最適化。MIPLIB 3.0 のギャップ閉じ率 (1 時間):

    | 問題 | MIR 閉包 | 参考 |
    |---|---|---|
    | pp08a | 96% | CG 閉包 4% |
    | fixnet6 | 94% | — |
    | gesa3 | 82% | — |
    | set1ch | 63% | — |
    | modglob | 61% | — |
    | qiu | 28% | split 閉包 (Balas–Saxena) 78% |
    | rout | 16% | split 閉包 71% |
    | mas74 / mas76 | 6.7% / 6.5% | — |
    | markshare1/2・pk1・stein27/45 | **0%** | split 閉包でも 0% |

  - ロットサイズ・固定費用では、MIR 系がギャップの大部分を閉じる。**ナップサック等式型 (markshare) は、どの閉包でも上がらない。**
- **Balas & Saxena, Math. Prog. 113(2):219–240, 2008. DOI 10.1007/s10107-006-0049-5 (△)**: split 閉包。混合問題で平均 70〜80% を閉じる (要旨の版で数字が食い違う)。
- **Dash & Goycoolea, "A heuristic to generate rank-1 GMI cuts" (OO 2009/10 要旨 ◎、MPC 2010 は ✕)**: 最適基底以外の基底からもランク 1 の GMI を作る。ランク 1 の MIR の大きな部分を取れ、timtab2 を解いた。
- **Fischetti & Salvagnin, "A relax-and-cut framework for Gomory mixed-integer cuts", MPC 3:79–102, 2011 (△)・SCIP 9 の Lagromory (arXiv:2402.17702 ◎)**
  - GMI を LP に足さず、ラグランジュ項として目的に入れて別の基底を巡る。
  - SCIP では 1000 秒以上の問題で速いが、簡単な問題で遅く、全体では得がないので既定オフ。
- **Balas & Perregaard, Math. Prog. B 94:221–245, 2003 (△)・Balas & Bonami, MPC 1:165–199, 2009 (△)**: 単体表の上のピボットで lift-and-project の (強化 GMI) カットを作る (CglLandP)。
- **2 行カット: Andersen ほか IPCO 2007 (△)・Basu, Bonami, Cornuéjols, Margot, IJOC 23(4), 2011 (arXiv:1701.06589 ◎)・Dey, Lodi, Tramontani, Wolsey, IJOC 26(2), 2014 (△)・Dash, Günlük, Vielma (OO 2011/06 ◎)**
  - GMI に対する上積みは小さく、設定に左右される。MIPLIB の表の行は疎で、効く場面が少ない。
  - cross カットは、GMI 25.8% → 37.1% の閉じ率と引き換えに、GMI の数百倍の時間がかかる。

### 2.3 構造のカット

- **Achterberg & Raack, "The MCF-separator", MPC 2(2):125–165, 2010. DOI 10.1007/s12532-010-0015-3 (ZIB-Report 09-38 の OO 版 ◎)**
  - SCIP の網設計の集合: ノード 56〜67% 減、時間 47〜68% 減。avub の根の閉じ率 31.1% → 72.5%。
  - CPLEX の 1388 問: 影響 9.3% の問題で、時間 17.9% 減。
  - 当方には移植がある (固定費用網型では止めている)。
- **Gu, Nemhauser, Savelsbergh: lifted flow cover (Math. Prog. 85:439–467, 1999 △)・sequence independent lifting (J. Comb. Optim. 4:109–129, 2000 △)**: 当方には SCIP 移植の lifted simple generalized flow cover がある。
- **Günlük & Pochet, "Mixing mixed-integer inequalities", Math. Prog. 90:429–457, 2001 (△)・Pochet & Wolsey, "Production Planning by Mixed Integer Programming", Springer 2006 (△)**
  - 同じ連続変数を共有する MIR の基底の不等式を混ぜる mixing。ロットサイズの (l,S) 不等式・path・拡張定式化。
  - MIR 閉包で閉じ切らない残り (pp08aCUTS は MIR 63% 対 split 96%、set1ch は 63% 対 90%) を埋める候補。
- **zero-half: Koster, Zymolka, Kutschka, Algorithmica 55:375–391, 2009 (ZIB-Report 07-10 ◎)・Andreello, Caprara, Fischetti, IJOC 19(2), 2007 (△)**
  - 厳密分離はノード 26% 減・時間 158% 増、発見法で約 20% 速い。純 0-1・組合せ構造向き。

### 2.4 選び方

- **Turner, Berthold, Besançon, Koch, CPAIOR 2023, LNCS 13884:52–68 (arXiv:2212.07231 ◎)**
  - 解析的中心からの距離で測る尺度は、根の下界とノードで最良。ただし根の時間の 25〜32% を使い、総時間では安い尺度が勝つ。
  - 根の LP の 87.5% に双対退化がある。
- **Wesselmann & Suhl, 2012 (OO 2012/12 ◎)**: 選択で LP に足すカットを 70% 以上減らし、時間はおおむね改善。ただし尺度に敏感。
- **Dey & Molinaro, Math. Prog. 170:237–266, 2018 (arXiv:1805.02782 ◎)・Deza & Khalil, IJCAI 2023 (arXiv:2302.09166 ◎)**: 総説。

### 2.5 その他

- **局所カット (local cuts): Chvátal, Cook, Espinoza, MPC 5:171–200, 2013 (△)**: 小さな空間に写して凸包の面を厳密に求める。
- **ノードで局所的に成り立つカット: Berthold, Francobaldi, Hendel "Learning to Use Local Cuts" (OO 2022/06 ◎)**: Xpress で、ノードで局所カットを使うかを学習で決めて改善を報告。上の local cuts とは別物。
- **Witzig, Berthold, Heinz, MPC 13(4):753–785, 2021 (OO 2019/12 ◎)**
  - 双対証明を相殺・MIR で強めて選別する。SCIP で 7% 速く、解析全体では 10% 速い (最難問で 37%)。
  - 当方の「双対証明の CMIR」(既定) に当たる。
- **Mexi ほか "Cut-based Conflict Analysis in MIP", INFORMS JoC 2025, DOI 10.1287/ijoc.2024.0999 (arXiv:2410.15110 ◎)**
  - MIPLIB 2017 で 636 → 644 問、時間 5% 減。
  - 当方の `CUTCONF` は 58 問 −0.4% で中立だった。
- 確かめられなかったもの:
  - 依頼にあった "Mixed-integer rounding with bounds" という題の論文は見つからなかった。c-MIR の VUB 置き換えのことなら 2.1 節に当たる。
  - Benders 型の強化は今回調べていない。
  - markshare 型の格子基底縮小 (Aardal ほか) は ✕。

## 3. 案 (見込みの高い順)

前提は 2 つある。

1. 文献は「1 行・集約から作るカットは MIR でほぼ十分」(Fukasawa–Goycoolea・Avella ほか) で一致している。当方はこの部分 (c-MIR・経路集約・flow cover・MCF) をすでに持つ。
2. 3.3 節の型は、カットで上がらない型 (ナップサック等式: markshare2・mad・CMS750_4・crna。MIR 閉包・split 閉包でも 0%) と、上がるのに使い切れていない型 (milo・berkel・50v-10・lotsize・uct-subprob・gen-ip002) に分かれる。

なので案は「使い切れていない型に効く、今ないもの」に絞った。

### 案 1: ノードで局所的に成り立つカット (局所の境界で作る c-MIR・flow cover・経路集約)

- **狙う型**: 木が大きく (ノード 10⁵〜10⁶)、根の後に下界が止まる小さい混合の問題。gen-ip002・icir97_tension・csched007・milo・lotsize。
- **根拠**:
  - SCIP・Xpress・CPLEX は、ノードの局所の境界で分離し、局所カットとして持つ (Xpress は学習で使い分けて改善、Berthold ほか ◎)。
  - 当方は全部のカットを大域の境界で作る。そのため、分枝で境界が締まったノードでは、VUB や整数列の補変数化が締まった境界を使えず、カットが弱い。
  - 当方の木の分離は、元の行・tableau・プールだけで、経路集約は回らない (1.3 節)。
- **手持ちとの差**: 局所カットは無い。カットのプール・LP の行は大域だけで、ノードを離れるときに外す仕組みは無い。
- **作りの大きさ**: 中。
  - `generate_cuts` に局所の境界を渡すのは小さい。
  - 局所カットを、ノードの LP の行として入れて親に戻るときに外す扱い (待ち行列のノードの保存した基底との整合、スレッド間で共有しない) が要る。
- **決め打ちの値**: 新しい値は要らない。今の木の分離の頻度・本数をそのまま使う。
- **最初の確かめ**: 1 スレッドで gen-ip002・lotsize・milo の 3 問。局所カットの有無で、ノードあたりの下界の伸びと 600 秒の下界を比べる。

### 案 2: 集約の選び方を「境界に乗らない連続変数を消す」問題として解く (Sparsity-driven Aggregation)

- **狙う型**: 連続変数と VUB の多い混合 (固定費用・ロットサイズ・網)。lotsize・milo・berkel・50v-10・uct-subprob・CMS750_4 の連続部分。
- **根拠**: Xu ほか 2025 (◎)。100 秒以上の難しい問題で時間 0.95 倍・ノード 0.91 倍、集約行に残る bad column は 2.45 → 0.37 本。MIR 閉包の表 (◎) では、この型は MIR 系でギャップの 60〜96% を閉じうるので、集約の質が効く。
- **手持ちとの差**:
  - 当方の経路集約は 2 系統 (HiGHS 移植・Marchand–Wolsey 型) とも貪欲 1 本ずつ (最大 6 段) で、bad column が残った行から c-MIR を作っている。
  - 過去の `AGGRSEL`・`SCIPAGG`・`PATH_FRACSTART` は「相手の行の選び方」の手直しで閉じた。今回の案は選び方の作りそのものを替える。
- **作りの大きさ**: 中。
  - 始点の行ごとに、局所の小さな lasso (近傍の行だけ) を重み付けの反復で解いて集約の重みを決め、`generate_cuts` に渡す。
- **決め打ちの値**: lasso の正則化の重みと反復回数が要る。論文の値をそのまま使い、閾値は足さない。
- **注意**: 簡単な問題で遅くなる報告 (1.18 倍) があるので、根だけ・手間の上限つきで始める。
- **最初の確かめ**: lotsize・milo・berkel で、根の閉じ率と集約行の bad column の数を比べる。

### 案 3: 別の基底からのランク 1 GMI・MIR (Dash–Goycoolea の発見法、relax-and-cut の考え)

- **狙う型**: 根のラウンドの上限で止まり、長く回せば上がる型 (milo 69.7 → 85.7%・berkel 34.1 → 55.9%・50v-10・uct-subprob)。双対退化で根の下界が動かない問題。
- **根拠**:
  - 長く回すと上がるのは、同じ基底のまわりのカットを重ねている (ランクが上がり、数値が悪くなる) からとみられる。ランク 1 のまま別の基底から作れば、同じ時間でより多く閉じる見込み。
  - Dash–Goycoolea (◎ 要旨): ランク 1 の MIR の大きな部分を取り、timtab2 を解いた。
  - Turner ほか (◎): 根の LP の 87.5% に双対退化がある。
  - Lagromory は SCIP で難しい問題に効くが全体では得がない (◎)。なので、ラグランジュではなく軽い方 (別の基底を数個巡るだけ) から始める。
- **手持ちとの差**:
  - 当方には MPSEP (別の最適基底 1 個、5 本まで、停滞したラウンドだけ) と、最適面の頂点での分離がある。
  - 別の基底は「最適面の中」に限られ、本数も少ない。
  - 長く回す設定 (ROOTSTOP) は P で損だった。量を増やすのではなく、元の LP の行 (カットを足す前) の別の基底からランク 1 を作る点が違う。
- **作りの大きさ**: 小〜中。MPSEP の仕組みを使って、元の行だけの LP の別の基底 (目的を少し動かした基底など) で tableau の CMIR を作る。
- **決め打ちの値**: 巡る基底の数が要る (論文は数〜十数)。最初は MPSEP と同じく停滞したラウンドだけに限り、新しい閾値は足さない。
- **最初の確かめ**: milo・berkel・50v-10 で、同じ根の時間での閉じ率を比べる。

### 案 4: ロットサイズ・mixing の構造の検出と (l,S)・mixing 不等式

- **狙う型**: ロットサイズ・生産計画 (lotsize、CMS750_4 の一部か。型の確認が要る)。
- **根拠**:
  - Pochet & Wolsey 2006 (△)・Günlük & Pochet 2001 (△): 単一品目の (l,S) 不等式は凸包を与える。
  - MIR 閉包の表 (◎) で、pp08aCUTS は MIR 63% に対し split 96%、set1ch は 63% 対 90%。MIR で閉じ切らない残りがある。
  - SMS (murg) と同じく、構造を見つけて行を足す形は当方で効いた前例がある。
- **手持ちとの差**: mixing・(l,S) は無い。HiGHS の path の移植は mixing を除いている。
- **作りの大きさ**: 中〜大。在庫の流れの行 (s_{t−1} + x_t = d_t + s_t) と、段取りの VUB (x_t ≤ M y_t) の検出、(l,S) の分離 (動的計画で O(T²))。
- **決め打ちの値**: なし (形で検出する)。
- **最初の確かめ**: lotsize と P・240 の中で、検出に当たる問題を数える (SMS の scan と同じ形)。

### 案 5 (参考、カット以外): ナップサック等式型の再定式化

- markshare2・mad・CMS750_4・crna は、どの閉包でも下界が上がらない (◎ MIR 閉包の表で markshare は 0%)。カットの案は効かない。
- 格子基底縮小による再定式化 (Aardal ほか、✕) か、分枝の工夫が要る。今回の範囲外として記録だけ残す。

## 4. まとめ

- **1 行・集約から作る MIR 系は、当方にほぼ揃っている** (c-MIR・経路集約・flow cover・MCF・implied bound・双対証明の CMIR)。文献でも、1 行のカットは MIR でほぼ十分とされる。
- 他のソルバーとの差が出やすいのは、次の 3 点。
  1. ノードの局所の境界を使うかどうか (案 1)。
  2. 集約の質 (案 2)。
  3. 根で同じ基底のまわりに積み重ねるか、別の基底からランク 1 を取るか (案 3)。
- 構造が分かる型では、murg の SMS と同じく構造の行が効く (案 4)。
- markshare 型はカットでは上がらない (案 5)。
- 見込み・手間の順の勧め:
  1. 案 1 (局所カット): 3.3 節の木の大きい型に広く当たる。
  2. 案 3 (別の基底のランク 1): 小さく作れる。
  3. 案 2 (集約の作り替え)。
  4. 案 4 (ロットサイズの構造): 当たる問題を数えてから。
