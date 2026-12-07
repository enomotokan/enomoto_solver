# CP・LCG と SAT 系 (CDCL・疑似ブール・MaxSAT) を強く・速くする技法の調べと、取り込みの候補 (2026-12-07)

受け持ち: session_01HrNYnFd1iwz3Vd6h7No3wd (HEAD5 経由の利用者の依頼)。前の調べ analysis/cpsat_presolve_20261207 の続き。
読むだけの調べで、コードは変えていない。外へは何も送っていない。ビルド・計測はしていない。

- 論文の書誌と中身は、私の知識からの記述 (今回は外のサイトを開いていない)。著者・年・会議は広く引かれるものだけを挙げたが、
  **報告されている効き目は、論文の主張の要旨 (定性) にとどめた**。数字が要るときは原典で確かめること。
- 「今ある」の欄は、src/mip/lcg.rs・conflict_pool.rs・prelcg.rs・logic.rs・domain.rs・lcgthread.rs・hybrid.rs・mod.rs を読んで確かめた
  (要所の値 VSIDS の 0.95・Luby × 100・溜めの上限 1 万は 2 度目に読んで確かめた)。
- 試した記録は docs/backlog.md と analysis/ (lcg_20261202・learn2_20261205・tpool_20261207・prelcg_20261206・lcgleaf_20261206・lcgleafq_20261207・
  lcglite_20261206・lcgthread_20261206・lcgwaste_20261207・rootlcg_20261206) から拾った。
- 印: 【ある】既定で入っている、【一部】一部または既定は切、【ない】、【試・損】試して効かなかった・保留、【FinV】FinV が担当 (重ねない)。

## 0. 今の LCG の姿 (確かめた事実)

- 衝突解析: domain.rs の `analyze_multi_bumps` (HiGHS 式、段ごとに UIP の節)。LCG は最後の段の 1-UIP の 1 本を使う。
- 説明は遅延 (伝播では理由に行の番号だけを記録し、解析のときに `explain_change` で作る)。行の理由は大域の境界で足りない分だけを寄与の大きい変更から選ぶ (余裕による弱め)。
  境界リテラルの値の持ち上げ (lifting) はない。
- 行の伝播は min/max の活動量の増分の更新 (watched 型ではない)。学んだ節は 2WL。0-1 の行から節・at-most-one を見つける論理の見方 (logic.rs) は LCG で既定。
- 分枝は VSIDS (増分を 1/0.95 倍)。phase saving と暫定解・LP 解の phase。再スタートは Luby × 100 衝突。後戻りは非時系列だけ。
- 学んだ節の削除: 溜め 1 万本で LBD の大きい半分を捨てる。木の溜めは上書きの輪 (5000、年齢 1000)。TPOOL (試作) で 2WL と分けた溜め。
- inprocessing: PRELCG (切) の failed literal・両側の共通の境界・同値だけ。包含・vivification・BVE・BCE・HBR・推移簡約はない。
- 学ぶのは節だけ (PB・線形の制約は学ばない)。並列は LCGTHREAD (既定 `efi`): LCG → 木に節・解・閉じたこと、木 → LCG に打ち切り値と phase。

## 1. 節の扱い (inprocessing・削除・最小化)

| 技法 | 論文 | 中身 | 報告の効き目 | 今ある | 入れる見込み・手間 |
|---|---|---|---|---|---|
| 学んだ節の再帰的な最小化 | Sörensson & Biere, SAT 2009 "Minimizing Learned Clauses" | 学んだ節の文字のうち、ほかの文字の理由から導けるものを再帰的に外す (MiniSat 2.2 の標準) | 節が大きく短くなり、ほぼすべてのソルバーの標準 | 【一部・試・損】局所の自己包摂だけ (`LCGX=e`、切)。bnatt400 で除いた変更 40%、全体の PI はわずかに悪化 (lcg 12・15 節) | 境界リテラルでの再帰は「同じ列のより弱い境界が導けるか」の判定が要る。中。LCGX=e の悪化の理由 (最小化の費用か節の質か) を先に分ける |
| 2 値の含意による最小化 | Glucose (Audemard & Simon) の実装 | 学んだ節の UIP の文字から 2 値節で含意される文字を外す | 安く効く | 【ない】 | 2 値の節・clique の表があれば安い。小 |
| 学んだ節の vivification | Luo, Li, Xiao, Manyà, Lü, IJCAI 2017; Li, Xiao, Luo, Manyà, Lü, Li, AIJ 2020 | 学んだ節の文字を 1 つずつ否定して伝播し、矛盾・含意で節を縮める | SAT 競技の上位 (Maple 系・CaDiCaL・Kissat) の標準 | 【FinV】 | FinV が担当 |
| 包含・自己包含の簡約 | Eén & Biere, SAT 2005 (SatELite) | 学んだ節どうし・元の節で包含されるものを消し、自己包含で文字を外す | 標準 | 【FinV】 | FinV が担当 |
| BVE (変数消去) | Eén & Biere, SAT 2005 | 変数を消して、その節を解消の結果で置き換える (節が増えない範囲) | SAT の前処理で大きい | 【ない】 | MIP の前処理には行の代入・集約がある。0-1 の節だけの部分 (logic.rs の見方) に限るなら中。目的のある問題では列を消すと LP と合わない。見込みは小 |
| BCE (blocked clause) | Järvisalo, Biere, Heule, TACAS 2010 | 解消で恒真になる節を消す | 前処理として中 | 【ない】 | 満たし方の保存 (後処理で値を直す) が要る。MIP の行には効きにくい。見込み小 |
| inprocessing の枠 | Järvisalo, Heule, Biere, IJCAR 2012 "Inprocessing Rules" | 探索の途中で前処理の規則を回し直す正しさの枠 | 標準の考え方 | 【一部】PRELCG の回の区切り | 正しさの枠として PRELCG・LCG の reduce の時に使う。設計の参照 |
| 同値の代入 (ELS、強連結成分) | 古典 (Aspvall, Plass, Tarjan 1979 の 2-SAT)。Van Gelder 2005 ほか | 2 値の含意のグラフの強連結成分で x=y・x=¬y をまとめて代入 | 標準 | 【一部】PRELCG の組の対 (a,b)・(¬a,¬b) を 1 組ずつ | 長さ 2 の節・プロービングの含意・clique の行の含意を 1 つのグラフに入れて Tarjan。間接の同値も拾う。小〜中。CP-SAT も同じ形 (cpsat_presolve 7.1 節) |
| failed literal probing | Lynce & Marques-Silva, SAT 2003 ほか | 文字を仮に置いて伝播し、矛盾なら否定を固定 | 標準 | 【一部】前処理のプロービング (既定) と PRELCG の `probe_sweep` (切) | 既にある。最終形の目標 (プロービングの LCG 化) で一本化 |
| hyper-binary resolution / unhiding | Bacchus, AAAI 2002; Heule, Järvisalo, Biere, LPAR 2011 "Efficient CNF Simplification based on Binary Implication Graphs" | プロービングの伝播で 2 値節を直接作る。含意のグラフの時刻印で推移簡約・同値・余分な文字を安く見つける | 安く効く | 【ない】 | プロービングの「片側の含意」を 2 値節として conflict_edges に出す所はある。推移簡約で表を小さく保つ。中 |
| 学んだ節の削除: LBD | Audemard & Simon, IJCAI 2009 (Glucose) | 衝突の段の数 (LBD) で節の良さを測り、悪い半分を捨てる | 標準 | 【ある】溜め 1 万で LBD の大きい半分 | — |
| 3 段の溜め (tier) | Oh, SAT 2015 ("Between SAT and UNSAT")・MapleCOMSPS・Kissat | LBD ≤ 2 は残す、中くらいは使われた間だけ残す、残りは活動度で捨てる | 削除の損を減らす | 【試・損】`LCGX=c` (使われた回数 / LBD) は bnatt400 18.6 → 27.9 秒 | 閾値 (2・6) は決め打ち。閾値なしにするなら「最近の衝突で使われたか」だけで段を分ける。見込み中。TPOOL の溜めの方針と一緒に決める |
| 節の活動度 (CHB 型) | Liang et al. (下の 2 節) | 節の使われ方で残す | 中 | 【ない】 | 3 段の溜めの最下段に使う |

## 2. 探索 (分枝・phase・再スタート・後戻り)

| 技法 | 論文 | 中身 | 報告の効き目 | 今ある | 入れる見込み・手間 |
|---|---|---|---|---|---|
| VSIDS / EVSIDS | Moskewicz et al., DAC 2001 (Chaff); MiniSat (Eén & Sörensson, SAT 2003) | 衝突に関わった変数の活動度を上げ、指数で減衰 | 標準 | 【ある】減衰 0.95 の決め打ち | — |
| LRB | Liang, Ganesh, Poupart, Czarnecki, SAT 2016 | 分枝を多腕バンディットとみなし、変数が衝突の学習に寄与した割合を報酬にする | MapleSAT が SAT 競技 2016 で上位 | 【ない】 | 活動度の更新を置き換えるだけで小。VSIDS との交互 (MapleCOMSPS は時間で切り替え) の決め打ちを避けるなら、成果報酬で 2 つを配る形にできる |
| CHB | Liang, Ganesh, Poupart, Czarnecki, AAAI 2016 | 衝突の履歴に基づく報酬で分枝 | VSIDS と同等以上の報告 | 【ない】 | LRB と同じ手間 |
| phase saving | Pipatsrisawat & Darwiche, SAT 2007 | 後戻りで外した値を覚え、次も同じ値を置く | 標準 | 【ある】 | — |
| target phase・rephasing | Biere & Fleury, POS 2020 "Chasing Target Phases"; CaDiCaL・Kissat | 最も長く矛盾なく割り当てた trail を target として保ち、phase を定期的に original・inverted・best・random・暫定解 (walk) に入れ替える | SAT の満たせる問題で大きい | 【ない】(`LCGPHASE=l` は切) | 小〜中。暫定解 (FJ・Local-MIP) を phase に入れる口はあるので、best・walk の phase は自然。入れ替えの周期は決め打ちになりやすい → 成果報酬で選ぶ |
| 再スタート: Luby | Luby, Sinclair, Zuckerman, IPL 1993 | 決め打ちの列で再スタート | 標準 | 【ある】Luby × 100 | — |
| 再スタート: Glucose 式 | Audemard & Simon, CP 2012 "Refining Restarts Strategies for SAT and UNSAT" | 直近の LBD の平均が全体の平均より悪いと再スタート。満たせそうなら止める (blocking) | UNSAT に強い | 【ない】 | 窓の長さ・係数 (50・0.8) が決め打ち。指数移動平均の 2 本 (速い・遅い) の比べにすると窓の値が残る。中 |
| stabilizing mode | Oh, SAT 2015; CaDiCaL・Kissat (Biere) | 再スタートの多い形 (UNSAT 向き) と少ない形 (SAT 向き) を交互に | 標準 | 【ない】 | 交互の長さを成果報酬で決めれば閾値なし。中 |
| chronological backtracking | Nadel & Ryvchin, SAT 2018; Möhle & Biere, SAT 2019 | 後戻りの段が遠いとき、1 段だけ戻して trail を保つ | 大きな問題で効く | 【ない】 | trail の不変条件が崩れるので、LCG の境界リテラルの説明 (段の順) を直す必要。手間大。見込み小 |
| ローカルサーチとの組 | Cai, Zhang, Luo ほか (CCAnr・SLS と CDCL の組)。Kissat の walk | 局所探索の解を phase にする | 満たせる問題で効く | 【一部】FJ・Local-MIP の解を phase に (PRECHAIN L) | 既にある。LCG の target phase と結ぶ |

## 3. LCG・CP 特有

| 技法 | 論文 | 中身 | 報告の効き目 | 今ある | 入れる見込み・手間 |
|---|---|---|---|---|---|
| LCG の基本 | Ohrimenko, Stuckey, Codish, Constraints 2009 "Propagation via Lazy Clause Generation" | 伝播器が説明の節を出し、SAT の学習に乗せる | CP の大幅な高速化 | 【ある】 | — |
| 遅延した説明・境界リテラルの直接の表し | Feydy & Stuckey, CP 2009 "Lazy Clause Generation Reengineered" (Chuffed の元) | 整数の境界リテラル [x≥k] をその場で作り、説明は要るときだけ作る | 前の LCG より速い | 【ある】(遅延した説明、境界リテラル) | — |
| 説明の持ち上げ (lifting)・一般化 | Schutt, Feydy, Stuckey, Wallace, Constraints 2011 "Explaining the cumulative propagator"; 線形では Achterberg 2007 (下の 6 節) の弱め | 説明の境界リテラルの値を、その推論にちょうど要る所まで緩める (より一般の節になる) | 節が強くなり、探索が減る | 【一部】大域の境界で足りない分だけを選ぶ。値の持ち上げはない | 線形の行: 余裕 (slack) をリテラルに配って値を緩めるだけ。小〜中。閾値なし。**候補** |
| 衝突の節の強化 (decision → UIP の選び直し、強い節) | Feydy & Stuckey 2009; Gange, Stuckey ほか | 境界リテラルの節で、同じ列の文字をまとめ、より強い UIP を選ぶ | 中 | 【一部】同じ列・同じ側は一番きつい値 1 つにまとめる | — |
| 線形の伝播の増分化・watched | Chai & Kuehlmann, DAC 2003 (Galena)・Devriendt, Gleixner? 等 → 確実なのは Devriendt, Gocht, Demirović, Nordström, Stuckey, AAAI 2021? (未確認) | 係数の大きい項だけを見張り、余裕が見張りの係数を下回るまで行を起こさない | 長い 0-1 の行で伝播が速くなる | 【一部】min/max の活動量の増分の更新 (変わった行を待ち行列に) | 長い行が多い問題で効く。中。今の増分の形でどれだけの時間かを先に測る (lcgwaste の診断と同じ形で) |
| Chuffed | Chu (Chuffed, 2011〜)、Feydy・Stuckey | LCG の参照の実装。活動度の分枝と探索の注記の交互 | MiniZinc 競技の上位 | 参照 | — |
| Pumpkin | Demirović と TU Delft のグループ (2023〜、証明の記録つき LCG) | Rust の LCG。証明の記録 (proof logging) と説明の正しさの確かめ | 正しさの確かめ | 【ない】 | 証明の記録は誤答の調べに効く。手間大。既定の速さには効かない |
| nogood の強化 (backjump の節の短縮) | Katsirelos & Bacchus, AAAI 2005 "Generalized NoGoods in CSPs" | 等号・不等号の文字を使った nogood で、値の割り当てを一般化 | 中 | 【一部】境界リテラル | — |
| 遅延した節の生成の削減 (説明を学ばない・再計算) | Feydy, Schutt, Stuckey, CP 2011? "Semantic Learning"? (未確認) | 一時の説明節を溜めずに捨てる | メモリを抑える | 【ある】LCGTBL の直し (理由の表の溜まり) | — |

## 4. 疑似ブール・線形の学習

| 技法 | 論文 | 中身 | 報告の効き目 | 今ある | 入れる見込み・手間 |
|---|---|---|---|---|---|
| cutting planes 型の衝突解析 (RoundingSat) | Elffers & Nordström, IJCAI 2018 "Divide and Conquer: Towards Faster Pseudo-Boolean Solving" | 節でなく PB の制約を学ぶ。理由と衝突の制約を足し合わせ、割り算 (丸め) で係数を保つ | PB 競技で上位。節の学習より指数的に強いことがある | 【ない】 | 解析の作りを変えるので手間大。0-1 の行が主の問題 (bnatt・chromaticindex) で効く見込み。行の伝播はもうあるので、学んだ制約を行として持つのは自然 |
| LP と PB の融合 (Exact) | Devriendt, Gleixner, Nordström, Constraints 2021 (CP 2020 版あり) "Learn to Relax: Integrating 0-1 Integer Linear Programming with Pseudo-Boolean Conflict-Driven Search" | PB の CDCL に LP を伝播器として入れ、LP の Farkas・双対から PB の制約を学ぶ。LP の呼び方は手間の比で決める | MIP 型の 0-1 の問題で、LP なしの PB ソルバーより強い | 【一部】葉の Farkas・双対の証明を節に (LCGTHREAD `f`・LCGF・PRELCG `q`) | **最も近い先行**。こちらは節に落とすが、Exact は線形の制約のまま学ぶ。backlog の (B)・lpprobe の LCG 化の設計にそのまま使える。論文にする場合は先行として必ず引く |
| MIP の衝突解析に PB の推論 | Mexi, Berthold, Gleixner, Nordström, CP 2023 "Improving Conflict Analysis in MIP Solvers by Pseudo-Boolean Reasoning" | SCIP の衝突解析で、Farkas の行から始めて PB の解消 (丸め・弱め) で衝突の制約を作る | 0-1 の MIP で衝突の制約の質が上がる (中立〜小さい得の報告) | 【ない】 | 木の衝突解析 (domain.rs) の改良として。中〜大 |
| 線形の制約の 2WL / counter | Chai & Kuehlmann, DAC 2003; Sheini & Sakallah, JSAT 2006 (Pueblo) | PB の制約を見張りか数え上げで伝播 | PB で標準 | 【一部】 | 上の表の線形の伝播と同じ |
| core 型の MaxSAT | Fu & Malik, SAT 2006; Morgado, Heras, Liffiton, Planes, Marques-Silva, Constraints 2013 (サーベイ); OLL: Andres, Kaufmann, Matheis, Schaub, ICLP 2012 | 満たせない核 (core) を見つけて目的の下界を上げる | 最適化で強い。CP-SAT の core 働き手 | 【ない】 | 目的の下界を LP でなく core で上げる。LP の下界が弱い組み合わせの問題 (chromaticindex 型) で効く見込み。手間大 |

## 5. 並列

| 技法 | 論文 | 中身 | 報告の効き目 | 今ある | 入れる見込み・手間 |
|---|---|---|---|---|---|
| ポートフォリオと節の共有 | Hamadi, Jabbour, Saïs, JSAT 2009 (ManySAT) | 設定の違う CDCL を並べ、短い節を共有 | 標準の並列 | 【一部】LCGTHREAD は 1 本。木と節を受け渡す | — |
| 共有する節の量の調整 | Hamadi, Jabbour, Saïs, IJCAI 2009 "Control-Based Clause Sharing in Parallel SAT Solving" | 受け取る節の量が目標に合うよう、長さのしきい値を動かす (AIMD) | 決め打ちのしきい値より良い | 【ない】(長さの上限 max_len、LBD の制限なし) | 決め打ちをなくす形。CP-SAT の glue 節の束の調整も同じ考え。小。**候補** |
| Plingeling・Treengeling | Biere (SAT 競技の記述 2010〜) | 単位節・同値を共有する並列。Treengeling は cube と並列 | 競技の上位 | 参照 | — |
| Mallob | Schreiber & Sanders, SAT 2021 "Scalable SAT Solving in the Cloud" | 多数の働き手で節を集め、重複を除き、LBD で選んで配る | 大規模で強い | 【ない】 | こちらのスレッド数では過剰。重複を除く仕組みだけは参考 |
| Cube-and-Conquer | Heule, Kullmann, Wieringa, Biere, HVC 2011 | 先読みで問題を cube に分け、各 cube を CDCL で解く | 難しい組み合わせの問題で大きい | 【ない】 | MIP の木そのものが分割。LCG を木の部分木の担当として回す (backlog の LCG と木の配分) と近い |
| 決定性のある並列 | Hamadi, Jabbour, Piette, Saïs, JSAT 2011 "Deterministic Parallel DPLL" | 同期の区切りで節を受け渡し、結果を再現できる | 再現できる | 【一部】LCGTHREAD は手間の区切りで受け渡す (木は決定的でない) | こちらの「回の区切りで受け取る」方針と同じ。参照 |

## 6. MIP と SAT の融合

| 技法 | 論文 | 中身 | 報告の効き目 | 今ある | 入れる見込み・手間 |
|---|---|---|---|---|---|
| MIP の衝突解析 | Achterberg, Discrete Optimization 2007 "Conflict Analysis in Mixed Integer Programming" | 実行不能・打ち切りの LP の Farkas から、境界の変更の衝突のグラフを作り、節 (衝突の制約) を学ぶ | SCIP の標準。中くらいの得 | 【ある】木の衝突解析 (domain.rs) | — |
| 双対の証明の制約 (dual proof) | Witzig, Berthold, Heinz, CPAIOR 2017 "Experiments with Conflict Analysis in Mixed Integer Programming"; Witzig & Gleixner, INFORMS JoC 2021 "Conflict-Driven Heuristics for Mixed Integer Programming" | Farkas の行そのものを制約として溜め、伝播に使う。衝突の情報を分枝・発見法に使う | SCIP で得 | 【ある】(dual proofs、cut pool の伝播) | — |
| nogood learning in MIP | Sandholm & Shields, 2006 (AAAI の workshop 等) | MIP の木で nogood を学ぶ | 初期の報告 | 【ある】 | — |
| CP-SAT の LP を伝播器に | Perron, Didier, Gay ほか (OR-Tools、CPAIOR 2023 の解説ほか) | 双対値で 1 本の整数の行を作り、目的の下界・被約費用の固定・理由を兼ねる | 本体の強さの元 | 【一部】葉の LP の証明を節に | cpsat_presolve 5・7.1 節。節でなく行として LCG に持たせる |
| MIP の前処理の 2 値の含意・クリーク | Achterberg, Bixby, Gu, Rothberg, Weninger, INFORMS JoC 2020 "Presolve Reductions in Mixed Integer Programming" | clique の表・含意の表・clique の併合・プロービング | 商用の標準 | 【ある】(conflict_edges・clique の表・含意の表) | — |
| SAT の技法の MIP の前処理への応用 | Achterberg ほか 2020 の中の SAT 型の縮約、CP-SAT の前処理 | 同値の代入・failed literal・包含 | 標準 | 【一部】 | 上の 1 節 |

## 7. 取り込みの優先順の案 (効き目 / 手間、上位 8 件)

既にあるもの・FinV の担当 (包含・vivification)・試して損だったもの (LCGX=c の削除・LEARN2・LCGLITE) は除いた。

1. **境界リテラルの説明の持ち上げ (lifting)** — 線形の行の理由で、余裕を項に配ってリテラルの値をちょうど要る所まで緩める。
   節が一般になり、同じ節で多くのノードを刈れる。domain.rs の `explain` の中で閉じる変更で手間は小〜中。**閾値なし** (余裕の配り方は貪欲で、値の選び方に定数は要らない)。
   LCG の節と木の衝突の節の両方に効く。
2. **同値の代入を強連結成分で** — 長さ 2 の節・プロービングの含意・clique の行の含意を 1 つの含意のグラフに入れて Tarjan で x=y・x=¬y を取り、
   前処理の代入で消す。PRELCG の 1 組ずつの検出の一般化。手間は小〜中、**閾値なし**。推移簡約 (unhiding) で表を小さく保つのも同時に。
3. **target phase・best phase・rephasing** — 一番長く矛盾なく割り当てた trail と暫定解を phase の候補に保ち、どれを使うかを成果報酬で選ぶ。
   手間は小。決め打ちの周期は**成果報酬の配りで置き換えられる**。満たせる側 (解探し) の問題 (PRECHAIN L の型) で効く見込み。
4. **2 値の含意による学んだ節の最小化 (と再帰的な最小化の見直し)** — LCGX=e がわずかに悪化した理由を、費用か節の質かに分けてから。
   2 値の含意による最小化は安く、**閾値なし**。
5. **共有する節の量の調整 (ManySAT の control-based sharing)** — LCGTHREAD・LCGSHARE・TPOOL で木と LCG の間に渡す節の長さの上限を、
   受け取った節が実際に使われた割合で動かす。決め打ちの max_len・溜めの上限をなくす形。手間は小、**閾値なし** (目標を「使われた割合が上がる向き」に置く)。
6. **再スタートと stabilizing を成果で配る** — Luby と Glucose 式 (LBD の速い・遅い指数移動平均の比) の 2 つの方針を、成果報酬で交互の長さを決める。
   Glucose の窓・係数は決め打ちになるので、2 本の移動平均の比 (> 1 で再スタート) の形にすると係数は 1 だけになる。手間は中。
7. **LRB の分枝 (VSIDS との成果報酬の切り替え)** — 活動度の更新を置き換えるだけで手間は小。MapleCOMSPS の時間で切り替える決め打ちを、成果報酬に。
8. **PB 型の学習 / LP と PB の融合 (RoundingSat・Exact・Mexi ら 2023)** — 手間は大だが、backlog の最終形 (LP を伝播器に持つ LCG、lpprobe の LCG 化) の
   設計の先行で、論文にする場合は必ず比べる相手。まず葉の Farkas の行を節に落とさず行のまま LCG に持たせる (CP-SAT の `PropagateExactLpReason` と同じ形) 所から。

後回し (見込み小・手間大): BVE・BCE (MIP の行には効きにくい)、chronological backtracking (境界リテラルの説明の順を崩す)、core 型の MaxSAT (目的の下界の別の作り。
chromaticindex 型で試す価値はあるが大きい)、Pumpkin 型の証明の記録 (誤答の調べには役立つが速さに効かない)。

## 8. 注意

- 書誌の一部 (線形の watched 伝播の 2021 年ごろの論文、「Semantic Learning」) は記憶があいまいなので「未確認」と書いた。引くときは原典で確かめること。
- 効き目は SAT・PB の競技の問題での報告で、MIP の木と混ぜたときに同じだけ効くとは限らない。LCGX=c・LEARN2 のように、SAT で標準の技法が
  ここでは損だった例がある (節の溜めの方針・含意の表の扱いが木の衝突解析と干渉するため)。入れるときは、bnatt400・bnatt500・timtab1・mzzv42z・
  chromaticindex512-7 の組と P の 58 問で比べる。
