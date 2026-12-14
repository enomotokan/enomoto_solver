# PRELCG の `H` を外す広い比べ (2026-12-12、HEAD5 の依頼・利用者の承認)

[worse_primal_20261211 の 7.8.2](../worse_primal_20261211/README.md) の続き。そこでは 4 問 × 種 3 で、chromaticindex1024-7 は noH が速く (1T 0.61・4T 0.55)、
bnatt400 4T は H が効いていた (noH/H 2.55)。ここでは P58 と lcgproof に広げて、`H` (前処理の LCG の探索役の活動度・phase・再スタートの間隔を、根の問題に合わせて作り直す) を外したときの影響を見る。

- 腕: def (今の先端) と noH (`ENOMOTO_MIP_PRELCG_NOH=1`、3191cdde1 で入った診断。既定の道筋は変えない)。
- build: 4615ab3e5 (本体の作業木、`pip install -e .`)。計測の途中の push の merge で HEAD は進んだが、`_core` は build し直していない。結果の `commit` はすべて 4615ab3e5。
- 組:
  - p69: P58 ([p58.json](../lcggain_20261208/p58.json)) と lcgproof の 19 問 ([picked.json](../lcggain_20261208/picked.json)) の和 69 問 × 種 1・2 × 上限 60 秒
  - x4: chromaticindex1024-7・bnatt400・bnatt500・noswot × 種 1〜3 × 上限 120 秒
- 1T・4T とも回した。`OPENBLAS_NUM_THREADS=1`。台は 4 vCPU。
- **並べた本数: 1T は 4 本並べ、4T は 1 本ずつ。** 1T は 4 本並べのため、1 本で回すより解く時間が延びている。
  台本は (種, 問題) ごとに def と noH を続けて流すので、同じ (問題, 種) の対は同時に、同じ混み具合で走る。
- 台本: [run.py](run.py) (`python analysis/noh_20261212/run.py <p69|x4> <t1|t4> [並べる数]`)、集計 [agg.py](agg.py)。結果: [res.jsonl](res.jsonl) (600 行)。
- 時間は、解けなかった回を上限として [1 秒, 上限] に丸めた。解けたは optimal か infeasible。区間は、対ごとの log の比の t 区間。

## 結果

| 組 | 対 | 比 noH/def の幾何平均 (95% 区間) | 解けた数 def / noH |
|---|---|---|---|
| p69 1T | 138 | 0.986 (0.959〜1.014) | 97 / 96 |
| p69 4T | 138 | 0.999 (0.968〜1.031) | 110 / 110 |
| x4 1T | 12 | 0.820 (0.621〜1.083) | 10 / 12 |
| x4 4T | 12 | 0.706 (0.435〜1.145) | 11 / 12 |

crash は 0。両方とも解けた回で、目的値と状態の食い違いはない。

### 片方だけ解けた回

| 組・T・問題・種 | def | noH |
|---|---|---|
| p69 1T 30n20b8 種 1・2 | 46.5・46.4 秒 | 上限 (60 秒) |
| p69 1T qiu 種 1 | 38.2 秒 | 上限 |
| p69 1T bnatt500 種 1・2 | 上限 | 53.4・40.1 秒 (実行不能) |
| x4 1T chromaticindex1024-7 種 2・3 | 上限 (120 秒) | 62.3・61.9 秒 |
| x4 4T chromaticindex1024-7 種 3 | 上限 | 25.5 秒 |

### 大きく動いた問題 (問題ごとの幾何平均の比が 1.5 倍を越えるもの)

| 組・T | 問題 | 比 noH/def | 秒 def → noH (種ごと) |
|---|---|---|---|
| p69 1T | graph20-20-1rand | 0.40 | 4.1→2.1, 5.0→1.5 |
| p69 4T | physiciansched6-2 | 0.54 | 17.4→9.3, 23.2→12.6 |
| p69 4T | ns1208400 | 0.59 | 6.9→2.8, 3.2→2.8 |
| p69 4T | noswot | 1.52 | 3.9→8.3, 4.2→4.5 |
| x4 1T | chromaticindex1024-7 | 0.63 | 32.2→30.6, 上限→62.3, 上限→61.9 |
| x4 4T | noswot | 0.33 | 8.5→3.4, 12.3→3.3, 11.3→3.8 |
| x4 4T | chromaticindex1024-7 | 0.54 | 26.8→25.1, 29.3→22.9, 上限→25.5 |
| x4 4T | bnatt400 | 1.53 | 3.3→11.0, 10.0→10.7, 10.1→10.2 |

## 見立て

- P58 と lcgproof の全体では、1T・4T とも差がない (区間が 1 を挟み、幅は ±3%)。
- noH が効くのは chromaticindex1024-7 で、1T・4T とも上限に当たる種がなくなる (7.8.2 と同じ向き)。
- noswot は向きが揃わない: 4T で p69 の 60 秒の組では 1.52 (遅い)、x4 の 120 秒の組では 0.33 (速い)。種と回ごとの揺れが大きい。
- bnatt400 4T は def の種 1 だけが 3.3 秒と速く、ほかの種は両方とも 10 秒前後。7.8.2 の 2.55 は、def の速い回の運によるところが大きい。
- 1T の 30n20b8 (2 種とも noH は上限)・qiu は noH で悪くなり、bnatt500 は良くなる。

## 既定化 (2026-12-12、HEAD5 の依頼・利用者の判断)

H なしを既定にした (`A` が `H` を含まない。`ENOMOTO_MIP_PRELCG=APQJUKH` で前の形、診断の口 `ENOMOTO_MIP_PRELCG_NOH` は片付けた)。
[run.py](run.py) の腕は、def = `ENOMOTO_MIP_PRELCG=APQJUKH` (前の既定)、noH = 新しい既定に書き換えた (上の結果は書き換える前の口で取ったもの)。
確かめ (cargo test・check_default・fuzz・P58 1T の決定性 [det.py](det.py)・[res_det.jsonl](res_det.jsonl)) は
analysis/worse_primal_20261211 の 7.10 節と docs/improvement_history.md に書いた。
