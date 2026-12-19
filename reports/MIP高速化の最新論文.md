# 誤答対策と 4T 多様化を先に試す — 未調査の MIP 論文 16 本

ENOMOTO でまだ調べていない 2023〜2026 年の論文のうち、最も見込みが高いのは、いま直している誤答 (定義域が 1e9 程度の列に極小の係数がある問題) に直接効く 2 本である。1 本は **Hoen–Gleixner の B&B の判断の数値検証** (safe bounding を刈り込みのたびにかける)。もう 1 本は **Borst–Eifler–Gleixner の安全な丸めによる伝播と dual proof** で、LCG の節に誤った境界が入るのも防ぐ。速さの面では、次の 3 つが続く。**Adegbindin ほかの「LP 状態の誘導」** は、退化した根の最適面で別の基底から木を始め、MIPLIB 130 問でノード数の SGM を 2,574.7 → 1,198.0 に減らした。**PDFP の丸め** は、大規模な MIPLIB 2017 で最初の解を cuOpt より多く (424 対 401)、速く見つけた。**Hojny–Roy の sparse knapsack** は、係数の種類が 4 以下の knapsack 行だけを木の中で分離する手法で、難しい部分集合で約 19% 速くなった。注意すべき点が 2 つある。まず、4 つのノートを合わせても、**1T→4T の伸びを止めている逐次の根の段階 (余分な時間の約 60%) を直接並列化する新しい論文は見つからなかった**。Dai–Chen の 2 列 probing を空きスレッドに回す案が部分的に当たるだけである。次に、解なし 19 問の中心を占める時間割・勤務表型を名指しで解いた汎用 MIP ヒューリスティクスの論文もなかった。どの数字も著者の自己申告で、ソルバー・問題の集合・時間制限は論文ごとに違う。要旨や検索の要約からしか確かめられなかった数字には【未確認】と付けた。

## 優先順位: 正しさ 2 本、並列の多様化、最初の解、knapsack の順

下の表は、4 分野のノートを 1 本の順位にまとめたものである。順位は「ENOMOTO の既知の弱点に当たるか」「報告された数字の確かさ」「作る手間」を合わせて決めた。手間は ENOMOTO の既存の部品 (自前の双対単体法、最適面の別頂点、orbitope、FP、FJ、ALNS-CP) を前提にした見積もりである。

| 順位 | 論文 | 報告された効果 | 効く弱点 | 手間 | 確度 |
|---|---|---|---|---|---|
| 1 | Hoen–Gleixner, B&B の判断の数値の正しさ (arXiv:2412.14710) | NumDiff 50 問の約半数で誤った判断が 1 つ以上。浮動小数での確認だけで葉の 93.76〜99.69% を片づけられる | 誤答 (誤った刈り込み・実行不能の判定) | 小〜中 | 本文の表を確認 |
| 2 | Borst–Eifler–Gleixner, 証明つきの伝播と dual proof (arXiv:2403.13567) | exact な SCIP で MIPLIB 2017 benchmark が 23% 速くなり、結果は証明つき | 誤答 (伝播)、LCG の節の安全性 | 中 | 要旨 |
| 3 | Adegbindin ほか, LP 状態の誘導 (arXiv:2610.17268) | 解けた run 3,792 → 3,894、ノード数の SGM 2,574.7 → 1,198.0 | 4T で探索が多様にならない、seed による揺れ | 小〜中 | 要旨。portfolio 版の数字 |
| 4 | PDFP の丸め (arXiv:2611.03629) | 最初の解が 424 回 / SGM10 113.4 s (cuOpt は 401 / 195.0) | 解なしの大規模問題 (rail01/02 など) | 小〜中 | HTML 本文 |
| 5 | Hojny–Roy, sparse knapsack の LCI (arXiv:2412.14919) | 全体で −3.9%、難しい部分集合で 2680.59 → 2161.04 s | 一般の速さ、lifted cover の失敗 | 小 (第 1 段) | PDF の表を確認 |
| 6 | Dai–Chen, 2 列 probing の逐次版と並列版 (arXiv:2408.16927) | MIP Workshop 2024 の競技で 1 位。並列版の倍率は記載なし | 逐次の根・前処理でスレッドが遊ぶ | 中 | 要旨 |
| 7 | Anders–Codel–Heule, Orbitopal Fixing in SAT (arXiv:2601.16855) | 「対称性の多い問題で一貫して速い」【倍率未確認】 | LCG が対称な部分を何度も探す | 小〜中 | 要旨 |
| 8 | MT-FP, 複数軌道の FP (arXiv:2612.07691) | 8 軌道で実行可能になった回 136 → 148、最初の解の平均 −14.73 s | 解なし問題、4T の空きスレッド | 中 | 要旨 |
| 9 | Davies–Stuckey, trail を共有する LCG の並列化 (CPAIOR 2025) | 「中程度の worker 数で CP-SAT を改善」【倍率未確認】 | LCG と B&B の仕事の分け方 | 中〜大 | 書誌ページの抜粋のみ |
| 10 | MIP-DD, MIP の delta debugger (arXiv:2405.19770) | SCIP の修正 51 件のうち 24 件に貢献 | 誤答の再現例の縮小 | 小 | HTML 本文 |
| 11 | Patel, discounted pseudocost (arXiv:2407.06237) | ≥1000 s の層で時間比 0.92〜0.94 | 難しい問題での分枝の質 | 小 | PDF の表を確認 |
| 12 | Rothberg, crossover 2 本 (arXiv:2510.24429, 2511.13894) | 「平均 25〜50% 速い」【未確認】 | 根の LP が重い問題 (ex10 型) | 中 | 要旨のみ |
| 13 | Balans, 固定率の腕と焼きなまし (IJCAI 2025) | H-MIPLIB の primal gap 13.3% → 2.94% | gap の大きい問題 (解なし問題には効かない) | 小 | HTML 本文 |
| 14 | van Doornmalen ほか, 対称性と最適性の証明体系 (arXiv:2311.03877) | 速さの数字なし | 対称性・dual proof・LCG の節の共有の正しさ | 設計の参照 | 要旨 |
| 15 | Hendel ほか (2022) / Anderson ほか (2019), 木の大きさの推定と clairvoyant restart | 「MIPLIB 2017 で最大 20%」【未確認】 | in-tree restart、時間配分 | 中 | 書誌のみ |
| 16 | Berthold–Hendel, Learning To Scale (AAAI-21) | 数値の誤りが大きく減った【% 未確認】 | 係数の範囲が広い問題の数値 | 小 (規則だけなら) | 要約 |

15 位と 16 位は 2023 年より前の論文である。リポジトリの記録に出ておらず、同じ役目をする新しい論文も見つからなかったため、表に残した。17 位以下 (DW 分解の 3 本、Kazachkov–Balas、Bonami ほか、GPSCS、SST cuts、Scylla、GFORS、LB-RELAX、NuPBO-DeepOpt+、CostStart、ORDO、PSLP、BatchLP、N2N、Bayramoğlu ほか) は、分野ごとの節で扱い理由を述べる。

## 誤答対策は safe bounding と向きを決めた丸めの 2 段で組める

ENOMOTO の誤答は、Hoen–Gleixner の分類では「わずかに実行不能な解を受け入れる」か「誤った刈り込み・実行不能の判定」のどちらかに当たる見込みが高い。この論文は、SCIP 9.3 + SoPlex 8.0 が下す 3 種の判断 (整数実行可能と認める、LP を実行不能とする、部分木を刈る) を、後から exact な算術で確かめた。確かめ方は段階的で、浮動小数での確認、safe bounding、有理数の再構成、基底の exact な LU の順に進む。**浮動小数での確認だけで、葉の 93.76% (FPEasy) から 99.69% (NumDiff) が片づいた**。一方、係数の範囲が広い NumDiff 50 問では、**約半数で誤った判断が 1 つ以上あった**。alu10_9 では、実行不能とした葉のうち exact には実行可能なものが 46 個あった ([arXiv:2412.14710](https://arxiv.org/abs/2412.14710)、[HTML v2](https://arxiv.org/html/2412.14710v2))。論文が挙げた原因は、feastol 1e-6 でわずかに実行不能な解を受け入れることと、上下限のない変数である。上限のない問題では、浮動小数での確認の成功率が 65.18% に落ちた。feastol を 1e-9 にすると解の誤りは大きく減ったが、ノードが増え、blend2 が確かめられなくなった。ENOMOTO に持ち込むのは safe bounding (Neumaier–Shcherbina 型) である。双対の値と上下限から、向きを決めた丸めで LP の下界の確かな値を O(nnz) で出す。定義域 1e9 の列では y^T A の誤差が 1e9 倍に増幅されるが、safe bounding はまさにこの増幅を上下限込みで評価する。ただし、論文は「大きな上下限 × 極小の係数」を原因として名指ししてはいない。なお、カットと分枝のノートでは、同じ著者・同じ題名の CPAIOR 2025 版 (LNCS 15763) を「内容未確認」としていた ([Springer](https://link.springer.com/chapter/10.1007/978-3-031-95976-9_3))。数字は arXiv 版のものである。

伝播の側は Borst–Eifler–Gleixner が受け持つ。この論文は、exact な MIP ソルバーの中で、制約の伝播と dual proof の解析を安全な丸めで行い、**exact な SCIP で MIPLIB 2017 benchmark を 23% 速くした** ([arXiv:2403.13567](https://arxiv.org/abs/2403.13567))。この 23% は exact な SCIP の旧版との比較で、浮動小数の SCIP との比較ではない。ENOMOTO で使うのは手法の方で、活動量の上下限を向きを決めた丸めで計算し、新しい境界は緩める側に丸める。ENOMOTO では、これが SCIP 以上に重要になると考える。LCG の節は exact だという前提で使い回されるので、浮動小数で誤った境界が 1 つ節に入ると木全体に広がるからである。dual proof の部分は、Farkas から作る衝突節の安全化にもそのまま当たる。原因の切り分けには MIP-DD が役に立つ。MIP-DD は誤答を再現したまま問題を自動で小さくする道具で、**SCIP の MIP に関わる修正 51 件のうち 24 件に貢献した**。根本的な誤りの多くは、1 時間以内に数変数・数制約まで縮む ([arXiv:2405.19770](https://arxiv.org/abs/2405.19770)、[HTML v5](https://arxiv.org/html/2405.19770v5))。MIP-DD は SCIP のインタフェースに依存しており、ENOMOTO でそのまま使えるかは確かめていない。MPS を削る delta debugging を Python で書く方が早い。Berthold–Hendel の Learning To Scale は、標準のスケーリングと Curtis–Reid のどちらを使うかを、数値の誤りの起きやすさで選ぶ。2020 年から Xpress の既定である ([AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/16482))。学習を使わず「係数の範囲が広ければ Curtis–Reid」という規則だけでも取り入れられる。効果の % は【未確認】である。

入れる順序の提案は、(1) 葉の刈り込みと実行不能の判定に safe bounding をかける、(2) 伝播で向きを決めた丸めと、|a_j|·|x_j| の大きさに比例した余裕を取る、(3) 解を受け入れるときに相対の feastol で確かめる、である。これはノートの推論で、ENOMOTO では計測していない。「巨大な上下限 × 極小の係数」に絞って原因と対策を論じた 2023〜2026 年の論文は見つからなかった。

## 4T の伸びには多様化が効くが、逐次の根を直す論文はない

並列の分野で最も強い候補は Adegbindin ほかである。主張はこうだ。MIP の木は、根の LP の下界だけでなく「どの最適基底か」という状態も受け継ぐ。退化した最適面では、その状態が摂動や数値の経路で偶然決まり、分数の形・効いている行・分枝候補が変わる。そこで、最適面の上か近くで別の LP 状態を作って評価し、1 つを選ぶか、上位の状態を並列の portfolio として走らせる。**MIPLIB 2017 の 130 問 (1 問最大 50 seed) で、上位 5 つの方策により、解けた run が 3,792 → 3,894、ノード数の SGM が 2,574.7 → 1,198.0 になった**。人工の問題では、ばらつきの指標 WVS が 67% 減った ([arXiv:2610.17268](https://arxiv.org/abs/2610.17268))。ENOMOTO はすでに最適面の別頂点・MPSEP・`OPTFACE_PARCUTS` の部品を持つので、racing 段階の各スレッドに違う根の基底を持たせる形なら、木の共有の仕組みには手を入れずに済む。この案には 3 つの制約がある。portfolio の数字は計算資源を増やした上でのものであること。単一の状態を選ぶ版の効果は要旨にないこと。壁時計の並列の速さは報告されていないこと。もう一点、この手法は根の後の探索を多様にするだけで、**余分な時間の約 60% を占める逐次の根の段階そのものは短くしない**。探索の重複を減らす手段と見るべきである。同じ著者たちの別の論文は、ルートの退化・係数の範囲・前処理の削減量から WVS を予測した (MAE 0.058、Spearman 0.65)。この予測は、LP 状態の誘導を使うかどうかの判定と、ENOMOTO のベンチの揺れの評価指標に使える ([arXiv:2610.12876](https://arxiv.org/abs/2610.12876))。

逐次の根に最も近いのは Dai–Chen の 2 列 probing である。この手法は 2 つの列を組で仮に固定し、1 列ずつの probing より強い含意と衝突を得る。並列版は、組あたりの強さを少し捨てて、試す組の数を大きく増やす。逐次の試作は **MIP Workshop 2024 の計算競技 (新しい前処理) で 1 位** になったが、並列版の倍率は要旨にない ([arXiv:2408.16927](https://arxiv.org/abs/2408.16927))。前処理と根の段階で遊んでいる補助スレッドに組の probing を割り振れば、逐次の段階の「待ち」を有用な仕事に変えられる。得た含意は LCG にも渡せる。cuPSLP は、逐次に見える LP の縮約から並列性を引き出し、前処理の時間を PSLP の 1/11〜1/42 にした ([arXiv:2609.16182](https://arxiv.org/abs/2609.16182))。GPU 前提の LP 前処理なので順位には入れないが、負荷の偏りを避ける設計は、ENOMOTO の逐次の前処理をスレッド並列にするときの参考になる。2023〜2026 年に、共有メモリの 4〜16 スレッドで MIP の速さの新しい表を示した論文は、既出の Para-B&B・ReXi・HiGHS 以外に見つからなかった。分散メモリの N2N は 1,000 MPI プロセスで 22.52 倍だが、4 スレッドでの数字はない ([arXiv:2511.18723](https://arxiv.org/abs/2511.18723))。

## LCG スレッドの伸びしろは対称性と共有の正しさにある

LCG は証明の重い問題で強く効き、一般の問題では中立である。この中立を崩す候補は、衝突の作り方ではなく、対称性と並列の扱いにある。MIP の衝突解析は、既出の Mexi ほかの cut-based が今の到達点で、ENOMOTO の `CUTCONF` は −0.4% と揺れの範囲だった。これを越える 2023〜2026 年の MIP 向けの論文は見つからなかった。Anders–Codel–Heule は、MIP の orbitopal fixing を SAT に移し、対称性による推論を**単位節だけを静的に足す形**にした。これなら VSIDS などの学習の発見的手法を乱さない。報告は「対称性の多い問題で一貫して速く、ほかでの悪化は無視できる」というもので、倍率は【未確認】である ([arXiv:2601.16855](https://arxiv.org/abs/2601.16855))。ENOMOTO は orbitope の検出と orbital fixing をすでに持つので、その結果を LCG スレッドに根で確定する単位の固定として渡すだけなら、手間は小さい。

Davies–Stuckey は、CP-SAT を探索木の分割で並列化した。仕組みは 3 つある。worker の節の集まりが部分木に合わないと見えたら、その部分木を別の worker に付け替える。trail を共有する。work stealing と EPS を真似る Buffered Work Stealing を使う。報告は「中程度の worker 数で MiniZinc Challenge の性能を改善」というもので、倍率と DOI は【未確認】である。本文は research.google・Springer のどちらにも届かなかった ([Google Research の書誌ページ](https://research.google/pubs/parallelising-lazy-clause-generation-with-trail-sharing/))。いま 1 本で B&B の横を走る ENOMOTO の LCG スレッドについて、「どの部分木を LCG に回すか」を決める先行例の候補になる。正しさの土台としては、van Doornmalen–Eifler–Gleixner–Hojny の証明体系がある。0-1 向けの体系を連続変数・非有界変数を含む MIP に一般化し、対称性の処理・カット・前処理を同じ枠で証明する ([arXiv:2311.03877](https://arxiv.org/abs/2311.03877))。orbital fixing・dual proof・LCG の節が共存する ENOMOTO で、「対称性に依存して導いた事実をどの範囲で共有してよいか」を決める理論になる。過去に LexRed との併用で誤答が出た件の再発防止にも役立つ。Hojny ほかの stringent SST cuts は、分離を多項式に保ち、「他の方法を支配した」と報告している (倍率は【未確認】)。ただし stable set 型向けである ([arXiv:2311.06085](https://arxiv.org/abs/2311.06085))。

## 解なし 19 問には FP の丸めと軌道の多様化が届く範囲

最初に確認しておくと、2023〜2026 年の主ヒューリスティクスの論文で、ENOMOTO の解なし問題 (highschool1-aigio・physiciansched3-3・rail01/02 など) を名指しで「初めて解いた」ものはなかった。MIPLIB の news は solufile の更新件数だけを載せ、手法を書かない ([MIPLIB 2017 News Log](https://miplib.zib.de/news.html))。そのうえで最も持ち込みやすいのは PDFP の丸めである。PDFP は FP の射影を PDHG で直接解く手法で、**非零 10^6 以上の MIPLIB 2017 142 問 (568 回) で、最初の解が 2 軌道で 424 回 / SGM10 113.4 s となり、cuOpt の 401 回 / 195.0 s と FP 2.0 + cuPDLPx の 381 回 / 133.6 s を上回った** ([arXiv:2611.03629](https://arxiv.org/html/2611.03629))。ENOMOTO は射影を単体法で解くので、一次法の部分は要らない。持ち込むのは丸めの 2 点である。1 つ目は guarded 2 段 CPR で、LP 解で整数になっている座標を一括で固定し、伝播を 1 回だけ行い、矛盾したら逐次に戻る。2 つ目は、根の丸めの違反の総量が 5000 以上のときだけ「違反の増えが最小の整数値」に丸める規則で、FJ の jump 値の部品で書ける。trento1 で FP 1 回が 44.7 秒かかっていた型の問題に効く見込みがある。著者は「初期の計算実験」と断っている。

MT-FP は、同じ根から目的だけ違う FP の軌道を 8 本走らせ、**実行可能になった回を 136 → 148 に、最初の解の平均を −14.73 s にした**。これは軌道の多様化が効くことの証拠になる ([arXiv:2612.07691](https://arxiv.org/abs/2612.07691))。CPU では、primal simplex で基底を使い回せば安く解けるので、「解なしが続くときだけ 4T の 1 本を別の FP 軌道に回す」形が自然である。Balans は、8 種の destroy を固定率違いで 16 の腕にし、bandit と焼きなましで選ぶ。**H-MIPLIB で primal gap を 13.3% → 2.94%、primal integral を 514 → 244 にした** ([arXiv:2412.14382](https://arxiv.org/html/2412.14382))。ただし 20 秒以内に初期解があることが前提で、1 回 1 分のサブ MIP を 1 時間回す設定でもある。ENOMOTO で試すなら、「固定率を腕に分ける」「焼きなましで参照解を動かす」の 2 点を ALNS-CP に入れる程度にとどめる。Scylla は LP が 60 秒を超える部分集合で 82 勝 40 敗と報告されているが、この数字は検索の要約にしかなく【未確認】である ([arXiv:2307.03466](https://arxiv.org/abs/2307.03466))。PDLP の実装も要るので順位は低い。LB-RELAX は Balans の表で SCIP より悪かった (PG 24.2%) ([arXiv:2412.14382](https://arxiv.org/html/2412.14382))。GFORS は MIPLIB の数字がない ([arXiv:2510.27117](https://arxiv.org/abs/2510.27117))。NuPBO-DeepOpt+ は FJ2 の重み付けの細部の続きとして小さく試せるが、MIPLIB での数字を確かめていない ([JAIR](https://www.jair.org/index.php/jair/article/download/16626/27198/47946))。時間割・勤務表型は、MIP の主ヒューリスティクスの文献より、CP-SAT・PB 局所探索の側に答えがあると見る。

## カット・分枝・前処理・LP では小さく確かな改善だけが残る

カットでは、Hojny–Roy が唯一「汎用ソルバーの水準で計測し、すぐ持ち込める」論文だった。MIPLIB 2017 の knapsack の約 41% は係数が 4 種類以下である。SCIP で σ=4 の knapsack だけを木の中でも分離すると、**全体 (88 問) で 135.10 → 129.78 s、解けた問題が 84 → 86、(6000,7200) の難しい部分集合で 2680.59 → 2161.04 s** になった。厳密な LCI を足すと、最も難しい部分集合でさらに 7.7% 改善した ([arXiv:2412.14919](https://arxiv.org/pdf/2412.14919v2))。ENOMOTO では、lifted cover の一括投入が 40 問で SGM +3.0%、`NODE_CUT_ADAPT` も悪かった。行の種類で「木の中で分離する knapsack」を絞るのは、まだ試していない切り口である。第 1 段は、σ ≤ 4 の行に印を付けて既存の分離を木の中で呼ぶだけでよい。注意点として、改善は「木の中の分離を足した効果」と「厳密な LCI の効果」が混ざっており、HiGHS 系の分離器での再現もない。理論の 3 本はいずれもカットをルートに寄せる今の方針を支持する。Shah–Dey–Molinaro は、閉じた幅が小さいカットは木を小さくする保証がないことを示した ([arXiv:2402.05213](https://arxiv.org/abs/2402.05213))。Han–Kazachkov は、ルートにカットを集める配分が最小時間の木から大きく外れないことを示した ([arXiv:2610.31774](https://arxiv.org/abs/2610.31774))。Jiang のカットの予定の閾値の理論も同じ方向である ([arXiv:2607.06343](https://arxiv.org/abs/2607.06343))。ほかのカットの論文の扱いは次のとおり。Kazachkov–Balas はルートのギャップ閉鎖が中心で、手間が大きい ([arXiv:2303.00237](https://arxiv.org/abs/2303.00237))。Bonami ほかの 2 値化フローの MIR は、MIPLIB で計測していない ([arXiv:2511.22838](https://arxiv.org/abs/2511.22838))。Wang–Chen–Dai の厳密なリフティングは、ソルバー全体の時間を報告していない ([arXiv:2602.22640](https://arxiv.org/abs/2602.22640))。GPSCS の「スコアの落ち込みで本数を決める」は学習抜きで小さく試せるが、MIPLIB 全体での評価ではない ([arXiv:2610.29311](https://arxiv.org/abs/2610.29311))。

分枝では、Patel の discounted pseudocost が手間の最も小さい候補である。DPS(x) = PS0(x) + 0.2·PS1(x) で、1 段先の改善も擬費用に入れる。SCIP 9 の 720 組で、**≥1000 s の層の時間比は 0.92 (擬費用分枝との比較) と 0.94 (reliability 分枝との比較)、全体では 0.99〜1.00** だった。著者自身が「ノイズとも言える」と書いている ([arXiv:2407.06237](https://arxiv.org/pdf/2407.06237))。概念は SCIP 10 の ancestral pseudocost としてすでに記録にあり、この論文は効果の数字の出所になる。ENOMOTO の 58 問・短い時間制限のベンチでは揺れに埋もれるので、長時間の部分集合で測る必要がある。ノード選択の 2024〜2026 年の論文は、どれも学習型だった。restart の新しい論文も見つからなかった。そのため、時間配分の基礎は依然として Hendel ほかの木の大きさの推定 (INFORMS J. Computing 2022) と Anderson ほかの clairvoyant restart (AAAI 2019) である。どちらもリポジトリの記録にない ([ResearchGate](https://www.researchgate.net/publication/359873506_Estimating_the_Size_of_Branch-and-Bound_Trees)、[mlanthology](https://mlanthology.org/aaai/2019/anderson2019aaai-clairvoyant/))。「最大 20%」は検索の要約にしかなく【未確認】である。Bayramoğlu ほかの sparse learning は 1.1〜2.6 倍だが、クラスごとの学習が要るので ENOMOTO の既定には向かない ([arXiv:2604.00094](https://arxiv.org/html/2604.00094v1))。

前処理と LP は、新しい成果がほぼ GPU と一次法の側に集まっていた。BatchLP は完全強分枝の 1 回で 12〜488 倍速いが、MIPLIB の多くでは 28 スレッドの双対単体法が勝つ ([HTML](https://arxiv.org/html/2601.21990v1))。CPU に効く見込みがあるのは、根の LP が重い問題 (ex10 では crossover に約 47 秒) で使う Rothberg の crossover の改良だけである ([arXiv:2510.24429](https://arxiv.org/abs/2510.24429)、[arXiv:2511.13894](https://arxiv.org/abs/2511.13894))。「平均 25〜50% 速い」は検索の要約にしかなく【未確認】である。CostStart の観察は ENOMOTO の計測方法にすぐ使える。log の解く時間の分散のうち、ピボットの回数で説明できるのは 71% だが、命令数では 98.5% になる ([arXiv:2610.20892](https://arxiv.org/abs/2610.20892))。つまり、bg_lp_work などの仕事量は、反復の回数ではなく FTRAN・BTRAN の nnz で数えるべきだという裏付けになる。ORDO は、前処理の手順の順を入れ替えると時間の分布の裾が「数倍まで」広がると報告している (速さの数字は【未確認】) ([arXiv:2610.11294](https://arxiv.org/abs/2610.11294))。学習部は重いが、ENOMOTO の前処理のループの順の感度を測る動機にはなる。

汎用の DW 分解は、どの論文も「当たる問題を選べ」を支持していた。Lian ほかは、組で凸化したときだけ限界を上げる制約族の探索が最悪 k^w 回になることを示し、LP 双対の先読みを予測器に使った ([arXiv:2611.05726](https://arxiv.org/abs/2611.05726))。Kolter ほかは、強く退化した主問題では branch-and-price がほとんど効かないことを示した ([arXiv:2501.04563](https://arxiv.org/abs/2501.04563))。Yamin ほかは、低次元の DP になる部分問題なら arc-flow の拡張定式化で同じ限界が得られることを示した ([arXiv:2602.22589](https://arxiv.org/abs/2602.22589))。完全な branch-and-price の手間は大きく、600 秒の計測の組に当たる問題が何問あるかを数えるまでは優先しない。

## 結論

4 分野を並べると、ENOMOTO にとって最も確かな改善は「速さ」より「正しさ」の側にある。safe bounding と安全な丸めによる伝播は、誤答を直すだけでは終わらない。浮動小数の誤った境界が LCG の節として木全体に広がるのを防ぐので、LCG を併走させる構成ほど価値が上がる。速さの面では、文献の到達点は「同じ設定のまま初期状態 (根の基底、FP の軌道) を変えて多様にする」方向に集まっている。これは 4T の探索の重複と解なし問題の両方に、同じ枠組み (遊んでいるスレッドに別の初期状態を持たせる) で当たる。逆に、逐次の根の段階、時間割・勤務表型の最初の解、LCG が一般の問題で中立であることの 3 つには、最近の論文から直接の答えは出なかった。この 3 つは、ENOMOTO が自前の計測と設計で先に進むしかない領域である。

実行の順序としては、まず誤答修正の一部として safe bounding を入れ、MIP-DD 型の縮小で原因を切り分ける。次に、手間の小さい 3 つの実験 (LP 状態の racing、PDFP の guarded CPR、σ ≤ 4 の knapsack を木の中で分離) を並行して測る。【未確認】の付いた LCG 向けの 2 本 (Orbitopal Fixing in SAT と Davies–Stuckey) は、本文の倍率を確かめてから着手するのが、手間に見合う順である。

## 付録: 既出として本文から外した論文

各ノートは、`analysis/`・`docs/` の *.md を第一著者の姓・題名の特徴語・arXiv 番号で grep し、一致したものを除いた。

| 分野 | 既出の論文 | 記録の場所 |
|---|---|---|
| カット | Turner ほか context-aware cut selection (2307.07322)、analytic centers (2212.07231) | cutsel_ens_20261110.md、cutsurvey_20261204 |
| カット | Xu ほか、Dash–Goycoolea、local cuts、(l,S)、Lagromory、Turner ほか adaptive (2202.10962)、Mexi ほか cut-based conflict (2410.15110) | 依頼で除外 |
| 分枝 | PLSB (2312.07041)、Shah–Dey 重み付き幾何平均 (2507.09455)、Branching via cut selection (2306.06050)、SCIP 9/10 報告 (2402.17702、2511.18580)、aggregated implications (2607.04313) | plsb_20261110.md、survey_20261202 |
| 並列 | Para-B&B (2604.09556)、ReXi (2609.05954)、HiGHS 並列 MIP、FiberSCIP・Xpress・Carvajal ほか、UG racing、sunny-cp2・Gottwald ほか | survey_20261202、parpapers_20261204、lcgbb_lit_20261211 |
| 衝突 | Mexi ほか (2307.14166、2410.15110、2501.03390)、Witzig ほか、Achterberg 2007、Baauw ほか CP 2025、Devriendt ほか、IntSat、Rapid Learning、Bogaerts ほか JAIR 2023 | lcgbb_lit_20261211、survey_20261202 |
| 対称性 | DRCR (2603.12136、実装・既定化済み)、Hojny の反転対称性 (2405.08379)、sassy (2302.06351)、van Doornmalen–Hojny 統一枠組み (2211.01295)、Chu ほか 2014 | drcr_20261110.md、reflsym_20261112.md、sassy_20261110、survey_20261202 |
| 前処理・LP | 含意の集約 (2607.04313)、implied integrality (2504.07209)、PaPILO (2206.10709)、Liu–Lu crossover (2409.14715)、HiPO (2508.04370)、VIPR (1611.08832) | survey_20261202、docs/crossover.md、ipmprof_20261204 |
| ヒューリスティクス | HiGHS の研究 (2609.22938、FJ→Local-MIP・Scylla の名前・FPR)、FPR、ReXi、ParLS-PBO、cuOpt GPU (2510.20499)、CHAP (2605.05086)、Kempke–Koch (2503.10344)、Rothberg Gurobi 14 (2607.14483)、Local-ILP・Local-MIP・ParaILP、ViolationLS、DLS-PBO・NuPBO・AutoPBO、FP の改良 (EJCO 2023)、Chmiela ほか bandit LNS、MIPfeas | survey_20261202、lsboost_20261202、fpr_20261110.md、cuopt_20261202、bench_pos_20261202 |
| 分解 | 該当なし (DW・GCG・Benders の調査はリポジトリにない) | — |
