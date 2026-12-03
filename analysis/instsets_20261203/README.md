# instsets: MIPLIB の benchmark 240 問のほかに計測に使える公開の問題集 (2026-12-03、親の依頼・利用者の承認済み)

測定はしていない。外のサイトからは取るだけ (GET。何も送っていない)。大きなファイル (collection.zip 3.8 GB など) は落とさず、
一覧と要約だけを取った。

## 0. 届いたサイトと届かなかったサイト

この環境の通信は、許可された所にしか届かない。

- **届いた (curl)**: miplib.zib.de、plato.asu.edu (Mittelmann)、arxiv.org (export.arxiv.org を含む)。
- **届いた (web-fetch の道だけ)**: github.com (README・一覧のページ)。
- **届かなかった (通信の方針で拒否、または名前が引けない)**:
  - miplib2010.zib.de (MIPLIB 2010・2003)、coral.ise.lehigh.edu (COR@L)
  - sites.google.com (Distributional MIPLIB の置き場)、ecole.ai・doc.ecole.ai (ML4CO・Ecole の文書)
  - www.cril.univ-artois.fr (PB 競技会)、maxsat-evaluations.github.io (MaxSAT Evaluation)
  - sndlib.zib.de、steinlib.zib.de
  - galgos.inf.puc-rio.br (CVRPLIB)、or.dei.unibo.it (BPPLIB)、people.brunel.ac.uk (OR-Library)
  - www.om-db.wi.tum.de (PSPLIB)、www.itc2019.org
  - www.mipcompetition.org (MIP Workshop の競技会)、www.minlplib.org、qplib.zib.de、huggingface.co、zenodo.org
  - web.archive.org

  届かなかった問題集の行は「未確認」と書き、記憶で埋めていない。

調べは、手元の curl と web-fetch のエージェント 4 本で行った。エージェントの読んだページの URL は各節に書く。

## 1. 問題集ごとの表

| 問題集 | 置き場 | 形式 (MPS への手間) | 問題の数 | 大きさ | 既知の値 | 利用条件・引用 | 確認 |
|---|---|---|---|---|---|---|---|
| **MIPLIB 2017 collection** | https://miplib.zib.de (collection.zip 3.78 GB、問題ごとの .mps.gz も) | MPS (そのまま) | 1065 (benchmark 240 を含む)。benchmark 以外 825 = easy 516・hard 98・open 211 | 非零の中央値 9.4e4 (benchmark 以外)、90% 点 1.7e6、最大 3.6e7 超 | `miplib2017-v37.solu` (opt 792・best 206・inf 45・unbd 16・unkn 6) | 引用: Gleixner et al., MIPLIB 2017, Math. Prog. Comp. 2021 (doi 10.1007/s12532-020-00194-3)。サイトの注記「Most of the data files on this site have been converted, some optimal solutions are gathered from papers」 | ○ (一覧を `raw/miplib2017_collection.csv` に) |
| MIPLIB 2017 の付属の test | 同上 | 一覧 | easy-v19 749・hard-v31 104・open-v30 212・infeasible-v8 45・binary-v1 213・feasibility-v1 48 | — | 同上 | 同上 | ○ (`raw/*.test`) |
| MIPLIB 2010・2003 | miplib2010.zib.de | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |
| COR@L (Lehigh) | coral.ise.lehigh.edu (MIPLIB 2017 の links のページが案内) | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |
| **Distributional MIPLIB** (Huang ら、arXiv:2406.06954) | https://sites.google.com/usc.edu/distributional-miplib/home (届かない) | 本文に形式の記載なし。ほとんどの分野に生成器あり | 分野ごと・難しさごとの分布。合成は 1 分布 1000 問 (900 学習・検証、100 試験)。実問題は MIRP 20・NNV 588・SRPN 22/20 の試験 | 論文の表 2: 例 CA 易 二値 1000・制約 385、SC 1000 列・制約 500〜5000、OTS 難 連続 46423・制約 111804、MMCN 最難 BC 整数 68345・制約 96273 | 最適値の公開なし (Gurobi 10.0.3・1 時間の解けた数・平均時間を表に) | 付録 D: NNV は CC BY 4.0、ML4CO 由来 (LB・IP・MIRP) は BSD-3-Clause、CA・SC・MIS・CFLP は learn2branch (MIT) で生成 | △ (論文のみ) |
| **ML4CO (NeurIPS 2021)** | https://github.com/ds4dm/ml4co-competition (DATA.md、本体は Google Drive) | **MPS.gz** + JSON (初期の主・双対の界) | item placement 9900/100/100 (学習/検証/試験)、load balancing 9900/100/100、anonymous (= MIRPLIB 由来) 98/20/20 | DATA.md に記載なし。論文 (PMLR 176) では item placement の 1 問が品物 105・入れ物 10 | 最適値なし (SCIP の最初の主・双対の界だけ) | BSD-3-Clause。引用: Gasse et al., PMLR 176:220–231, 2022 | ○ (github・論文) |
| Ecole・learn2branch の生成器 | https://github.com/ds4dm/ecole (BSD-3)、https://github.com/ds4dm/learn2branch (MIT) | 生成器 (learn2branch は CPLEX LP を書く → MPS に直すのは 1 行) | 生成し放題。learn2branch の既定は set cover・独立集合・組合せオークション・施設配置の 4 種、各 14300 (学習 10000・検証 2000・試験 2000・大きさ違い 3×100) | set cover 500 行 × 1000 列 (密度 0.05)、独立集合 500 頂点、オークション 100 品 500 入札、施設配置 100 顧客 × 100 施設 | なし (自分で解く) | 引用: Gasse et al. NeurIPS 2019、Prouvost et al. arXiv:2011.06069 | ○ (github) |
| Mittelmann の付属 (MIPFEAS) | https://plato.asu.edu/ftp/mipfeas.html | — | benchmark の実行可能な 233 問 (240 問の部分) | — | 主積分の物差しで z* を使う | — | ○ (bench_pos の raw) |
| Mittelmann の付属 (pathological) | https://plato.asu.edu/ftp/path.html | 加工した MPS (`ftp/path/`) | 45 問 (MIPLIB 2017 の collection にあるのは 4、benchmark は 1) | 例: ns1954122 は 64 万行・64 万列・256 万非零 | 表に問題ごとの時間 | 記載なし | ○ |
| Mittelmann の付属 (infeasible) | https://plato.asu.edu/ftp/infeas.html | — | MIPLIB 2017 の「易しい」実行不能 32 問 (collection の中、benchmark と重なり 3) | — | 実行不能 | — | ○ |
| Mittelmann の古い MILP の置き場 | https://plato.asu.edu/ftp/milp/ | MPS.gz | 51 ファイル (2005〜2009 の頃の問題。dano3_*・markshare・neos* など) | 圧縮で 804 B〜1.6 MB | 記載なし | 記載なし (00README は未読) | ○ (web-fetch) |
| PB 競技会 (OPB) | www.cril.univ-artois.fr/PB24/ ほか | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |
| MaxSAT Evaluation | maxsat-evaluations.github.io | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |
| SNDlib・SteinLib | sndlib.zib.de・steinlib.zib.de | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |
| CVRPLIB・BPPLIB・OR-Library・PSPLIB・ITC 2019 | 各サイト | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |
| **PGLib-UC** (発電機の起動停止) | https://github.com/power-grid-lib/pglib-uc | JSON + MILP の定式化 (MODEL.tex、uc_model.py・uc_model.jl、EGRET)。MPS は配っていない → 付属の Python のモデルで書き出す手間 | 一覧に見えた分で 56 (ca 20・ferc 24・rts_gmlc 12) | 読んだページに記載なし | 記載なし | CC BY 4.0。集合ごとに引用 (Knueven・Ostrowski・Watson 2018 など)、版の番号を書くこと | ○ (github) |
| MIP Workshop の競技会・MINLPLib・QPLIB・Hugging Face・Zenodo の MILP | 各サイト | (未確認) | (未確認) | (未確認) | (未確認) | (未確認) | × 届かない |

## 2. 手元で扱える大きさ (16 GB・4 コア、600 秒)

rel240 (240 問、def_t4) で、非零の数と結果を見た (`select.py` と同じ材料)。

- 非零 ≤ 2e6 の問題は、ほぼ落ちずに回る (最大 RSS は 7 GB 前後まで)。2e6〜1e7 は時間切れが多い。
  落ちたのは neos-3402454-bohle (非零 9.0e6)・neos-5114902-kasavu (4.2e6)・rail02 (0.76e6、v021 だけ) の 3 問。
- benchmark の easy で非零 ≤ 2e6 の 221 問のうち、def_t4 が 600 秒で解けたのは 106 問 (0.48)。
  非零 > 2e6 では 12 問のうち 3 問。

MIPLIB 2017 collection の benchmark 以外 (825 問) の内訳:

| 状態 | 非零 ≤ 2e6 | 非零 > 2e6 |
|---|---|---|
| easy | **491** | 25 |
| hard | 83 | 15 |
| open | 179 | 32 |

## 3. 今の 240 問と重ならない数

- MIPLIB 2017 collection: 825 問 (benchmark 以外は全部重ならない)。そのうち手元で扱える easy は 491 問。
- Mittelmann の pathological: 45 問のうち 44 問 (benchmark と重なるのは 1 問)。MIPLIB 2017 の collection にないのは 41 問。
- Mittelmann の infeasible: 32 問のうち benchmark 以外 29 問 (どれも MIPLIB 2017 の collection の中)。
- ML4CO・Distributional MIPLIB・learn2branch・PGLib-UC は、MIPLIB と別の生成元。ML4CO の anonymous は MIRPLIB 由来。
  Distributional MIPLIB は ML4CO の LB・IP・MIRP を含む。

## 4. 順位 (足す価値と手間)

| 順 | 集合 | 足す価値 | 手間 |
|---|---|---|---|
| 1 | **MIPLIB 2017 collection の easy (benchmark 以外、非零 ≤ 2e6)** | 型の幅がいちばん広い (mixed 263・bin 74・int 49。タグ: 集合分割 159、優先順 171、ナップサック 65、ビンパッキング 42、指示 28)。既知の最適値つき。240 問と同じ形式・同じ台本で回せる | 小 (MPS.gz を 1 問ずつ取る。既存の `run_miplib_benchmark.fetch` が使える) |
| 2 | ML4CO の試験 (item placement 100・load balancing 100・anonymous 20) | 同じ生成元の問題が数多いので、LCG・探索役の効き目を「1 つの型で 100 回」測れる。item placement は多次元ナップサック、load balancing は混合 | 中 (MPS.gz のまま。置き場の Google Drive にこの環境から届くかは未確認。最適値はないので主ギャップ・主積分で見る) |
| 3 | learn2branch の生成器 (set cover・独立集合・オークション・施設配置) | 純な二値の型を大きさを変えて好きなだけ作れる (LCG・探索役の型ごとの効き目に向く)。施設配置は混合 | 中 (生成器を手元で回す。最適値は自分で解いて作る) |
| 4 | MIPLIB 2017 の hard (非零 ≤ 2e6、83 問) と Mittelmann の pathological (44 問) | 難しい問題・大きな問題での振る舞い (時間切れの主ギャップ・主積分) | 小〜中 (pathological は加工後の MPS。解けない前提で主ギャップを見る) |
| 5 | PGLib-UC | 実問題 (発電機の起動停止) の混合。MIPLIB にも UC 系はあるが少ない | 大 (JSON からモデルを組んで MPS に書き出す) |
| — | Distributional MIPLIB・PB・MaxSAT・SNDlib・SteinLib・CVRPLIB・BPPLIB・OR-Library・PSPLIB・ITC・COR@L・MIPLIB 2010/2003 | 型の幅は広がるはず | 未確認 (置き場に届かない)。網の許可を足せば調べられる |

## 5. 最初に足す集合の案 (`first_add.json`、`select.py` → `select.txt`)

- **条件**: MIPLIB 2017 collection の benchmark 以外、状態 easy、非零 ≤ 2e6、同じ group (生成元が同じ組) は 2 問まで。
- **結果**: **386 問**。型は mixed 263・bin 74・int 49 (240 問は mixed 151・bin 45・int 44)。
  大きさ (非零) は < 1e4 が 115、1e4〜1e5 が 172、1e5〜1e6 が 86、1e6〜2e6 が 13。実行不能 21 問を含む。
- **段 1** (`first_add.json` の `stage1_benchmark_suitable`): MIPLIB が「benchmark_suitable」と付けた 196 問
  (mixed 127・bin 45・int 24、実行不能 9)。
- **時間の見積り**: rel240 の def_t4 で、同じ条件の benchmark の問題は 1 回あたり wall 平均 356 秒 (解けた割合 0.48)。
  - 386 問 × 1 設定 × 1 種 ≈ 38 時間 (1 台)。1T・4T × 2 設定 (def と候補) なら約 153 時間 (rel240 と同じ 16 分担なら 1 分担約 10 時間)。
  - 段 1 の 196 問なら、1 設定 × 1 種で約 19 時間、4 通りで約 78 時間。
  - benchmark の問題は「解けるが難しい」ものを選んであるので、collection の easy は平均ではもっと速いはず。この見積りは多めに出ている。
- 次の候補: ML4CO の試験 220 問 (置き場に届くかの確かめが先)、learn2branch の生成器で型ごとに 100 問ずつ。

## 6. 回し方 (測るとき)

`first_add.json` の名前は MIPLIB 2017 のもの。なので、rel240 の台本 (`analysis/rel240_20261202/run.py`、`run_miplib_benchmark.fetch` で 1 問ずつ取る) の
問題の一覧を差し替えれば回せる。既知の値は `raw/miplib2017-v37.solu`。
