# ERRENS `ra` の既定化の確かめ (2026-12-26、HEAD5 の依頼、FVQq から引き継ぎ)

途中: 働く問題の比べを計測中 (`res_fire.jsonl`、集計 `sum_fire.py`)。
P58 の種 2・3 (1T、100 秒、`res_scan_p58.jsonl`) で働いたのは blend2・drayage-25-23・mas74・mas76 の 4 問だけ (eil33-2 は種 1 だけ)。新しく働く問題はなし。

- 札 `ENOMOTO_MIP_ERRENS=ra` (既定は切)。根の早めの再スタートに入る前に、見込みが合えば RENS・根の被約費用のサブ MIP・LP face を先に回す。
  中身とこれまでの計測 (turia 1T 0.80・4T 0.70、害の側 7 問 1T 0.983・4T 0.991) は analysis/losers_20261225/errens/README.md。
- 確かめる版は 2b542c2df7。数え方は `scan.py` (P58 と 240 問の和 256 問 `all256.txt`、1T 種 1)。

## 1. 働く問題の数 (1T 種 1、`res_scan.jsonl`)

上限 150 秒 (4 並列) で 256 問中 8 問: blend2・drayage-25-23・eil33-2・mas74・mas76 (P58)、gmu-35-40・irp・neos-4413714-turia。
暫定解を良くしたのは 6 問 (blend2・mas74 以外)。判定だけして回さなかったのは nw04・mushroom-best。
61 問 (`late61.txt`) は 150 秒で 100 ノードに届かなかったので、上限 420 秒で数え直した (`res_scan420.jsonl`): 加わったのは s250r10 だけ。合わせて **256 問中 9 問**。
34 問は 420 秒でも 100 ノードに届いていない (判定の行は出ていない。4 並列なので単独の 420 秒より手前まで)。

## 2. 働く問題 (`jobs_fire1.json`・`jobs_fire4.json`、種 1〜3、def と ra を続けて・順は交互、直列)

計測中。上限は 600 秒、gmu-35-40 と s250r10 は 300 秒。
