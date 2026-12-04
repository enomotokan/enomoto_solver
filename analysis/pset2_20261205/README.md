# pset2: 採否の比べの新しい問題集合 (G 集合と見張りの集合)

親 (HEAD5) の依頼 (利用者の承認済み、2026-12-04)。試作を既定にするかを決める比べを、今の P (58 問・60 秒) から次の 2 つに切り替える準備。
ここでは一覧と台本だけを作り、本計測はしない (rel240c で台が埋まっているため)。

## 1. G 集合 (主、64 問、上限 300 秒)

- 選び方: analysis/gap_others_20261203/gap.json の 125 問から、次を全部満たすものを取った。
  - cat A (当方が解けず COPT か HiGHS が解く) または B (当方が COPT の 5 倍以上遅い)。gap.json の 125 問はどちらか。
  - Mittelmann の COPT (`mitt.copt`) が解けていて、秒が 60 以下。gap.json の秒は手元の 600 秒相当に直した値。
  - nnz ≤ 1e6。
- メモリ: 外した問題はない。
  - 直近の rel240・rel240b・rel240c (16 GB の台) では、64 問のどれもメモリ不足 (-9) で落ちていない。いちばん大きいのは proteindesign121hz512p9 の 4T で約 9.1 GB、次が neos-4413714-turia の 4T で約 7.3 GB。
  - 古い計測では落ちた問題がある。11 月 3 日の mitt600 で 13 GB 台まで使って -9 で落ちたのが app1-2・chromaticindex1024-7・neos-4763324-toguru・supportcase18・uccase12。今の版の rel240 では 2〜3.5 GB に収まる。
  - ほかに crash した行もある。lpprobe・vsscip の -9 (RSS 0〜70 MB) と、cpsat の返り値 1 の行。どれも別の試作の計測で、記録された RSS は小さい。原因は確かめていない。今の版の rel240 では、同じ問題は落ちていない。
  - run.py は -9 が 2 回そろった回を crash で確定させる。本計測で落ちる問題が出たら、そのとき外して README に書く。
- 比べる量 (summ.py):
  - 解けた数。
  - ずらし 10 秒の SGM の比と、その 95% 区間。
  - 両方時間切れの回で、既知の値に対する主ギャップ・双対ギャップ・PI。
  - 1.25 倍超の遅れの一覧。

| 問題 | cat | 型 | nnz | COPT 秒 (600 秒相当) | rel240 def 1T 秒 | rel240 def 4T 秒 |
|---|---|---|---:|---:|---|---|
| 30n20b8 | B | 整数 | 109706 | 2.5 | 371 | 106 |
| CMS750_4 | A | 混合 | 44903 | 29.1 | >600 (time_limit) | >600 (time_limit) |
| app1-1 | B | 混合 | 18275 | 1.3 | 37 | 49 |
| app1-2 | A | 混合 | 199175 | 11.4 | >600 (time_limit) | >600 (time_limit) |
| beasleyC3 | B | 混合 | 5000 | 1.3 | 28 | 21 |
| bnatt400 | B | 0-1 | 21698 | 2.5 | >600 (time_limit) | 263 |
| bnatt500 | A | 0-1 | 27203 | 8.9 | >600 (time_limit) | >600 (time_limit) |
| brazil3 | A | 整数 | 133184 | 17.7 | >600 (time_limit) | >600 (time_limit) |
| cbs-cta | B | 混合 | 64388 | 2.5 | 7 | 56 |
| chromaticindex1024-7 | A | 0-1 | 270324 | 1.3 | >600 (time_limit) | >600 (time_limit) |
| chromaticindex512-7 | A | 0-1 | 135156 | 1.3 | 385 | >600 (time_limit) |
| comp07-2idx | A | 整数 | 86577 | 11.4 | >600 (time_limit) | >600 (time_limit) |
| dano3_5 | B | 混合 | 79655 | 46.8 | >600 (time_limit) | 373 |
| ex9 | B | 整数 | 517112 | 3.8 | 42 | 39 |
| fhnw-binpack4-4 | B | 混合 | 2332 | 3.8 | 実行不能 14 | 実行不能 33 |
| fiball | B | 混合 | 104792 | 3.8 | 53 | 27 |
| gen-ip054 | A | 整数 | 532 | 7.6 | >600 (time_limit) | >600 (time_limit) |
| gmu-35-40 | B | 混合 | 4843 | 34.2 | 503 | 410 |
| graphdraw-domain | B | 混合 | 2600 | 50.6 | >600 (time_limit) | 308 |
| irp | B | 0-1 | 98254 | 2.5 | 19 | 22 |
| istanbul-no-cutoff | B | 混合 | 71477 | 10.1 | 405 | 243 |
| lectsched-5-obj | A | 整数 | 239608 | 15.2 | >600 (time_limit) | >600 (time_limit) |
| map10 | A | 混合 | 549920 | 38.0 | >600 (time_limit) | >600 (time_limit) |
| mc11 | B | 混合 | 6080 | 3.8 | 84 | 26 |
| mzzv11 | B | 整数 | 134603 | 11.4 | 151 | 132 |
| mzzv42z | B | 整数 | 151261 | 8.9 | 64 | 52 |
| n3div36 | A | 0-1 | 340740 | 22.8 | >600 (time_limit) | >600 (time_limit) |
| neos-1171448 | B | 混合 | 131859 | 1.3 | 26 | 59 |
| neos-2746589-doon | A | 混合 | 271072 | 11.4 | >600 (time_limit) | >600 (time_limit) |
| neos-3046615-murg | A | 混合 | 1266 | 2.5 | >600 (time_limit) | >600 (time_limit) |
| neos-3216931-puriri | A | 混合 | 91691 | 15.2 | >600 (time_limit) | >600 (time_limit) |
| neos-3555904-turama | A | 0-1 | 793605 | 16.5 | >600 (time_limit) | >600 (time_limit) |
| neos-4300652-rahue | A | 混合 | 183616 | 58.2 | >600 (time_limit) | >600 (time_limit) |
| neos-4413714-turia | B | 混合 | 761756 | 20.3 | >600 (time_limit) | 511 |
| neos-4532248-waihi | A | 混合 | 525339 | 39.2 | >600 (time_limit) | >600 (time_limit) |
| neos-4738912-atrato | B | 整数 | 19521 | 16.5 | 356 | 107 |
| neos-4763324-toguru | A | 混合 | 266805 | 35.4 | >600 (time_limit) | >600 (time_limit) |
| neos-5107597-kakapo | A | 混合 | 19392 | 34.2 | >600 (time_limit) | >600 (time_limit) |
| neos-662469 | B | 整数 | 200055 | 43.0 | >600 (time_limit) | 394 |
| net12 | B | 混合 | 80384 | 3.8 | >600 (time_limit) | 207 |
| nexp-150-20-8-5 | A | 混合 | 42465 | 35.4 | >600 (time_limit) | >600 (time_limit) |
| ns1830653 | B | 混合 | 100933 | 15.2 | 319 | 188 |
| ns1952667 | A | 整数 | 335643 | 38.0 | >600 (time_limit) | >600 (time_limit) |
| nursesched-sprint02 | B | 整数 | 204000 | 3.8 | 33 | 25 |
| nw04 | B | 0-1 | 636666 | 3.8 | 21 | 26 |
| peg-solitaire-a3 | A | 0-1 | 28387 | 22.8 | >600 (time_limit) | >600 (time_limit) |
| pg5_34 | B | 混合 | 7700 | 6.3 | >600 (time_limit) | 143 |
| physiciansched6-2 | B | 混合 | 480259 | 2.5 | 24 | 20 |
| piperout-08 | B | 混合 | 44959 | 1.3 | 14 | 12 |
| piperout-27 | B | 混合 | 54662 | 1.3 | 18 | 16 |
| proteindesign121hz512p9 | A | 整数 | 629449 | 51.9 | >600 (time_limit) | >600 (time_limit) |
| proteindesign122trx11p8 | A | 整数 | 503427 | 10.1 | >600 (time_limit) | >600 (time_limit) |
| rail507 | B | 混合 | 468878 | 20.3 | 419 | 151 |
| rd-rplusc-21 | A | 混合 | 852384 | 48.1 | >600 (time_limit) | >600 (time_limit) |
| roi2alpha3n4 | B | 混合 | 878812 | 29.1 | 563 | 242 |
| satellites2-60-fs | A | 混合 | 125048 | 48.1 | >600 (time_limit) | >600 (time_limit) |
| sct2 | A | 混合 | 23643 | 34.2 | >600 (time_limit) | >600 (time_limit) |
| supportcase18 | A | 0-1 | 28920 | 5.1 | >600 (time_limit) | >600 (time_limit) |
| supportcase33 | B | 整数 | 211915 | 10.1 | 351 | 95 |
| supportcase6 | B | 整数 | 584976 | 32.9 | 238 | 231 |
| traininstance6 | B | 混合 | 32785 | 1.3 | >600 (time_limit) | 163 |
| triptim1 | A | 混合 | 515436 | 8.9 | 196 | >600 (time_limit) |
| uccase12 | A | 混合 | 419447 | 25.3 | >600 (time_limit) | >600 (time_limit) |
| unitcal_7 | B | 混合 | 127595 | 32.9 | 380 | 241 |

## 2. 見張りの集合 (20 問、上限 60 秒)

- 選び方: P (analysis/cbcimpl_20261029/probs.py) のうち、既定が 1T・4T とも全回 45 秒以内に解いた問題から取った。
  - 全回は lcgbankP・lsboost pdg・candp2 の def の、1T・4T それぞれ 7 回。条件を満たすのは 35 問。
  - そこから、これまで試作の上乗せの害が出た問題を優先して 20 問を選んだ。
  - 優先したのは nw04・binkar10_1・neos17・qiu・noswot・rout・blend2・dcmulti・graph20-20-1rand・physiciansched6-2・neos-860300・swath1 など。
  - 0.2 秒未満で解ける問題 (gr4x6・flugpl・gt2・sp150x300d) は、ずらし 10 秒では差が見えないので入れていない。
- 依頼にあった 10teams は入れていない。既定の 1T が 7 回とも 60 秒で解けていない (`安定して解く` に当たらない)。同じ理由で mc11・neos5・timtab1・roll3000 も外した。
  h80x6320d・eil33-2・mas76 も外した。1T で 53〜56 秒と上限に近いため。
- 比べる量は今の P と同じ: 解けた数、SGM の比 (区間つき)、勝ち / 負け、PI、1.25 倍超の遅れ。

| 問題 | def 1T 最大秒 (7 回) | def 4T 最大秒 (7 回) | 平均の実時間 1T / 4T |
|---|---:|---:|---|
| nw04 | 24.2 | 31.0 | 15.9 / 19.2 |
| binkar10_1 | 18.0 | 6.8 | 14.8 / 5.9 |
| neos17 | 7.5 | 5.6 | 5.8 / 4.1 |
| qiu | 45.4 | 15.2 | 36.6 / 12.8 |
| noswot | 14.5 | 10.1 | 12.5 / 5.1 |
| rout | 16.9 | 5.8 | 9.9 / 5.0 |
| blend2 | 0.7 | 2.6 | 1.0 / 1.4 |
| dcmulti | 2.1 | 1.6 | 1.8 / 1.6 |
| graph20-20-1rand | 10.1 | 5.4 | 8.1 / 4.2 |
| physiciansched6-2 | 22.4 | 33.8 | 20.7 / 22.1 |
| neos-860300 | 35.6 | 21.1 | 27.1 / 17.7 |
| swath1 | 40.7 | 26.6 | 32.5 / 19.1 |
| air03 | 9.0 | 6.1 | 6.4 / 4.4 |
| neos8 | 7.5 | 5.4 | 6.4 / 5.6 |
| mik-250-20-75-4 | 13.9 | 4.7 | 9.7 / 4.2 |
| markshare_4_0 | 19.3 | 3.2 | 11.1 / 3.1 |
| exp-1-500-5-5 | 8.9 | 8.7 | 6.1 / 6.1 |
| qnet1 | 5.1 | 2.5 | 3.9 / 2.5 |
| neos-3083819-nubu | 4.8 | 4.0 | 4.1 / 3.6 |
| neos-827175 | 6.8 | 7.7 | 6.0 / 6.4 |

## 3. 回し方

1. 版を決める: 全部の台で同じコミットを checkout し、ビルドする。
   - `cargo build --release` のあと .so を `python/enomoto_solver/` へ写す。または `pip install -e .`。
   - そのあと cargo test を通す。
2. 分担表を作る (1 台で 1 回): `python analysis/pset2_20261205/plan.py --arms def,X --threads 1,4 --seeds 1 --shards N`。
   - 腕は cfg.py の名前か、その場で定義する `名前:ENOMOTO_X=値+ENOMOTO_Y=値`。
   - 種を足すときは `--seeds 1,2`。遅い台があれば `--slow 8:1.25`。片方の集合だけ回すときは `--sets g` か `--sets guard`。
   - 同じ (問題, 種) の全部の腕・スレッドは同じ分担に入る。
   - shards.json に BUILD (既定は今の HEAD) と各設定の環境変数が入る。これをコミットして各台に配る。
3. 各台で `python analysis/pset2_20261205/run.py K` を回す (K = 分担の番号)。
   - 止まったら同じコマンドで続きから回る。2 時間の上限で止まったときも同じ。
   - 入っている版の src が shards.json の build と違えば始めに止まる。
   - 結果は res_sK.jsonl に書かれ、各行に集合・commit・機械が入る。
4. 集計: `python analysis/pset2_20261205/summ.py [--base def] [--perprob]`。G と見張りを分けて、スレッドごとに出す。

## 4. 1 回の比べの見積り

def と試作 1 本、1T・4T、種 1 での見積り。def の実時間を、G は rel240 の def、見張りは guard.json の平均から取った (上限で切って + 10 秒)。試作も同じとみる。

| 範囲 | 回 | 見積り (台の時間の合計) |
|---|---:|---:|
| G 集合 | 256 | 16.3 時間 |
| 見張り | 80 | 0.2 時間 |
| 両方 | 336 | 16.5 時間 (4 台なら各 4.1 時間、8 台なら各 2.1 時間) |
| 両方、種 1・2 | 672 | 32.9 時間 (8 台なら各 4.1 時間) |

- G は時間切れの問題が多く、300 秒の上限がほぼ時間を決める。rel240 で def が 600 秒で解けなかった問題は、300 秒で打ち切られる。

## 5. 試し回し (台本が通ることの確かめ)

