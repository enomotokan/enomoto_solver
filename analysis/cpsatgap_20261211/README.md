# CP-SAT が解けて当方がまだ解けない 27 問の測り直し (CPSATGAP、2026-12-11)

親 HEAD5 の依頼。CP-SAT は解けて当方 (ENOMOTO) がまだ解けない 27 問を測り直す。あわせて、CP-SAT のどの部品 (作業者) が改善解を
出しているかを調べ、当方に無い部品・弱い部品を問題ごとに当てる。

## 設定

- 版: 当方は e9e7b1fd4 の既定 (4 分担とも pip install -e . でビルド。台本を push したあとの先端。最初に書いた af5166673 から src が 11 ファイル進んでいる)。CP-SAT は ortools 9.15.6755 の既定の設定 (num_workers 4)。
- 4 スレッド・600 秒・種 1〜3。OPENBLAS_NUM_THREADS=1。27 問 × 種 3 × 2 ソルバー = 162 回。
- 同じ (問題, 種) の 2 回は同じ台で続けて回す (順は組ごとに入れ替える)。4 分担 (plan.py → shards.json、LPT、見積りは 1 分担 約 7 時間)。
  分担 0 (Epy2)・1 (Jwng)・2 (Ghq)・3 (Jwvr)。計測中はビルドしない。
- 台本: worker.py と run.py は analysis/cpsat_20261202 から写した。worker.py には、CP-SAT のログの改善解の行
  `#数字 秒 best:値 next:[...] 部品名` から (秒, 値, 部品名) を取る処理 (analysis/cpsatab_20261202/one.py と同じ取り方) を足し、
  結果の `inc` に残す。ログ全体は logs/ に置き、コミットしない。CP-SAT の解は元の問題に代入して確かめる (viol・obj_check)。
- 結果: res_s0〜3.jsonl (40・40・40・42 行)。集計は summ.py → summ.txt。

## 結果

### 全体

- 162 回。crash は CP-SAT の 1 回だけ (irish-electricity 種 2: 600 秒の上限で止まらず、run.py の 1500 秒の打ち切りで kill、RSS 1.6 GB)。当方の crash 0。
- 状態: 当方 optimal 5・time_limit 76。CP-SAT optimal 36・feasible 44・crash 1。
- CP-SAT の解は元の問題に代入してどれも実行可能 (viol ≤ 1e-6)。optimal なのに既知の値と違う回・infeasible はどちらもなし。
- 物差し analysis/primalset_20261211/summ.py (基準 = 当方、81 組) の表。結果の `solver` を `cfg` に写して渡した。CP-SAT が前処理で
  解いて改善の行を出さない 3 回 (cryptanalysiskb128n5obj16) は、終わった時刻を最初の解の時刻として履歴を 1 点足した。

  | 腕 | 解あり | 最初の解 SGM | PI 平均 | PI 勝ち / 負け (対 当方) | 最終の主ギャップ平均 |
  |---|---:|---:|---:|---|---:|
  | 当方 | 73 / 81 | 22.9 秒 | 0.426 | - | 0.333 |
  | CP-SAT | 80 / 81 | 7.2 秒 | 0.137 | 75 / 6 | 0.092 |

### CP-SAT のどの部品が改善解を出したか (summ.txt)

改善解の行の部品名を、主ギャップを縮めた量で重みづけ (問題ごとに和を 1 にし、27 問で足す。cryptanalysis は行なしで 26 問)。

| 分類 (部品) | 和 | 主に効いた問題 |
|---|---:|---|
| 木 LP なし (no_lp・core。LP なしの節学習つき探索と、目的の下界をコアで上げる探索) | 13.1 | academictimetablesmall・atlanta-ip・gfd・puriri・kumeu・kakapo・physiciansched・rail01・rail02・square47・irish・jarama・protein121 |
| LNS (graph_var・graph_arc・graph_dec・graph_cst・rnd_var・rnd_cst・rins_pump) | 6.3 | brazil3・map10・map16715-04・ns1644855・opm2-z10-s4 |
| 木 弱い LP (default_lp) | 3.7 | traininstance2・trento1・supportcase10・splice1k1 |
| FJ・LS (fj_restart*・ls_restart*) | 3.0 | supportcase18・doon・snowy・protein122 (多くは最初の解) |

- **最初の解**は FJ (fj_restart*) か no_lp/core が出す。**最後の解** (詰め) は LNS か no_lp/core か default_lp。
- LNS は回数が多い (irish で 400 回など) が、縮めた量は小さい問題が多い。量で効くのは no_lp・core。

### 問題ごと: 当方に無い・弱い部品と、手配済みの打ち手

打ち手: (A) 行の塊の LNS (Gzxc、BLOCKLNS。12-11 に段 A で効かず閉じた)、(B) LCG を解探しに (EwwjY、LCGPRIMAL。暫定解がない間だけ)、
(C) Wedelin 型 (未手配)、(D) DLSTRICT の退行 (GJ8h。DLREGR で先端では再現せず)、(E) PRIMAL4T (FnawU、4T の解探しの退行の調べ)。

| 問題 | 当方 (種 1〜3) | CP-SAT | 効いた CP-SAT の部品 | 当方に無い・弱い部品 | 当たる打ち手 / 要るもの |
|---|---|---|---|---|---|
| academictimetablesmall | 解あり、主ギャップ 1 (z* = 0) | 6〜9 秒で証明 | no_lp・core 100% | 暫定解の後も LCG で目的を詰める探索 | (B) は最初の解の前だけなので当たらない → **LCG の改善の役 (目的 < 暫定解の制約つき)** が要る。(D) は先端で解決済み |
| atlanta-ip | ギャップ 4〜6% | 最初の解 5〜7 秒、22〜25 秒で証明 | core 98% | コアで下界を上げつつ解を出す探索 | (B) の改善の役版。証明側も |
| brazil3 | ギャップ 40〜70% | 4〜23% | LNS 65% (graph_var・graph_arc)・core | 変数グラフの近傍の LNS | (A) は閉じた。(E) で「揺れ」とされた問題。**変数・制約グラフの近傍の LNS (ALNS-CP の近傍の追加)** |
| cryptanalysiskb128n5obj16 | 2 種で 85〜100 秒に証明、1 種は解なし | 前処理で 6〜22 秒に証明 | 前処理 | 前処理 (CP-SAT の presolve) | どれも当たらない → **前処理の強さ** (何が効くかは CP-SAT の presolve のログで要確認) |
| gfd-schedulen180f7d50m30k18 | 最初の解 101〜119 秒、3 種とも証明 | 最初の解 52〜57 秒、53〜59 秒で証明 | no_lp 100% | 最初の解までの LCG | **(B) が直接当たる** (LCGPRIMAL のねらいの問題) |
| irish-electricity | 最初の解 88〜109 秒、ギャップ 1〜31% | 12〜13 秒、2% | no_lp・core 72% | 最初の解の速さ・LCG の改善 | (B) が最初の解に当たる。詰めは (B) の改善の役版・(E) |
| map10 | ギャップ 2〜4% | 0 (2 秒で最適値) | LNS 59%・default_lp | 近傍の LNS | (E)。**グラフ近傍の LNS** |
| map16715-04 | 2 種で最適値に届くが証明なし | 最初の解 2〜3 秒、54〜77 秒で証明 | LNS・default_lp | 証明 (解はほぼ同じ) | どれも当たらない → **証明側** |
| neos-2746589-doon | 最初の解 14〜17 秒 (CP-SAT より早い)、ギャップ 2〜3% | 0.04〜0.25% | FJ 49%・LNS 35% | 改善の LNS | (E)。LNS の詰め |
| neos-3216931-puriri | ギャップ 12〜53% | 1〜2 秒で証明 | core 64%・no_lp | 目的の下界からの LCG 探索 | (B) の改善の役版 ((E) §5.3 の locks の当たり外れの問題でもある) |
| neos-3656078-kumeu | ギャップ 2〜6%、1 種は最初の解 120 秒 | 0.4〜1% | no_lp 92% | LCG の改善 | (B) の改善の役版 |
| neos-4338804-snowy | ギャップ 0.4% | 0.1 秒に解、6〜12 秒で証明 | FJ・core | 証明と詰め | (B) の改善の役版・証明側 |
| neos-5104907-jarama | 3 種とも解なし | 27〜40 秒に解、25〜28% | core・no_lp 59% | 最初の解の LCG | **(B) が直接当たる** |
| neos-5107597-kakapo | ギャップ 59〜70% | 最初の解 1 秒以内、59〜129 秒で証明 | core 63%・LNS 35% | 暫定解の後の LCG・LNS | (B) は当たらない (当方は 1 秒で解あり) → 改善の役版 |
| ns1644855 | 最初の解 266〜365 秒、ギャップ 71% | 20〜55 秒、36〜48% | LNS 75% | 最初の解の速さ・LNS | 最初の解は (B)、詰めは **グラフ近傍の LNS** |
| opm2-z10-s4 | ギャップ 3〜7% | 5% | LNS 70%・FJ 21% | ほぼ互角 | 差は小さい。(E) |
| physiciansched3-3 | 最初の解 99〜152 秒、22〜28% | 24〜35 秒、12〜16% | no_lp 83% | 最初の解の LCG | **(B) が直接当たる** (LCGPRIMAL のねらいの問題) |
| proteindesign121hz512p9 | ギャップ 2% | 186〜381 秒で証明 | no_lp 51%・LNS 47% | LCG の改善・証明 | (B) の改善の役版 |
| proteindesign122trx11p8 | ギャップ 0.7〜1% | 13〜15 秒で証明 | FJ 47%・no_lp 39% | 同上 | 同上 |
| rail01 | ギャップ 81〜88% | 0.3〜1.5% | no_lp 77%・LNS 23% | 集合被覆の解探し | **(C) Wedelin 型が当たる型** (集合被覆)。LCG の改善の役版も |
| rail02 | 1 種は解なし、2 種は 518〜540 秒に解、40〜54% | 21〜32 秒、22〜26% | no_lp 85% | 同上 | **(C)**。最初の解は (B) |
| splice1k1 | ギャップ 20〜66% | 70〜76 秒で証明 | default_lp 49%・no_lp 39% | 弱い LP の木の潜り | どれも決め手でない。(E)・(B) の改善の役版 |
| square47 | 3 種とも解なし | 30〜32 秒に解、75〜88% | no_lp 68% | 根の LP が終わらない (MEMGUARD、(E) §5.1 で既知) | (E) で既知の件。**LP を待たない LCG の解探し** ((B) が根の LP の間も回るなら当たる) |
| supportcase10 | 最適値に届くが証明なし | 16〜23 秒で証明 | default_lp・no_lp | 証明 | **証明側** |
| supportcase18 | ギャップ 4% | 2% | FJ 88% | FJ の詰め | 当方にも FJ はある。差は FJ の改善の続け方 (目的つきの再出発) |
| traininstance2 | ギャップ 3〜6% | 0 (最適値) | default_lp 75% | 弱い LP の木の潜りでの改善 | (E) |
| trento1 | ギャップ 4e-6〜85% (種で大きく揺れる) | 8e-5〜5.5% | default_lp 77%・LNS | 同上 | (E) |

### まとめ (HEAD5 への報告と同じ)

- CP-SAT との差の大半は **no_lp・core (LP なしの節学習つきの探索と、コアで下界を上げる探索)** が、暫定解が出た**後も**改善を続けること
  (13/26 問でいちばん多く縮めた)。(B) LCGPRIMAL は暫定解がない間だけなので、直接当たるのは jarama・physiciansched3-3・gfd・(rail02・irish の
  最初の解) の 3〜5 問。**暫定解の後も LCG を「目的 < 暫定解」の制約で回す改善の役** があれば、academictimetablesmall・atlanta-ip・puriri・
  kumeu・kakapo・protein 2 問・snowy・rail01 も的に入る。
- LNS が主の 5 問 (brazil3・map10・map16715-04・ns1644855・opm2) は CP-SAT の graph_var・graph_arc (変数・制約のグラフの近傍) が効く。
  (A) BLOCKLNS は閉じたので、ALNS-CP に近傍の種類を足すのが候補。
- (C) Wedelin 型は rail01・rail02 (集合被覆) に当たる型。(D) DLSTRICT の退行は先端で直っていて、この 27 問の差には出ていない。
  (E) PRIMAL4T は square47 (根の LP・MEMGUARD)・puriri・brazil3 を扱っている。
- 証明だけの差: map16715-04・supportcase10 (当方も最適値に届く)。前処理の差: cryptanalysiskb128n5obj16。
