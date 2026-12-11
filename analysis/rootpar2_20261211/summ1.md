# ROOTPAR2 段 1: 4T の既定 (def) と w の比べ

- 結果: res1_s0.jsonl, res1_s1.jsonl, res1_s2.jsonl, res1_s3.jsonl。回 424、組 212
- 版: {'1d4b5fa0a': 424}、台: {'Intel(R) Xeon(R) Processor @ 2.10GHz / 16 GB': 318, 'Intel(R) Xeon(R) Processor @ 2.30GHz / 16 GB': 106}
- crash・killed: 0 []、答えの食い違い: 0 []

| 群 | 組 | 解けた (def / w) | 時間 SGM (def / w) | 比 w/def (秒+1 の幾何平均) | 根の段の秒 (def / w の幾何平均) | 根の割合 (def / w) | 片方だけ解けた (def / w) |
|---|---|---|---|---|---|---|---|
| 全部 | 212 | 173 / 173 | 14.2 / 14.1 | 0.988 | 1.80 / 1.79 | 0.257 / 0.257 | 1 / 1 |
| P58 60 秒 | 174 | 143 / 143 | 11.2 / 10.9 | 0.979 | 1.63 / 1.59 | 0.307 / 0.304 | 1 / 1 |
| lcgproof 300 秒 | 38 | 30 / 30 | 34.6 / 35.6 | 1.029 | 2.88 / 3.08 | 0.114 / 0.119 | 0 / 0 |
| def の根の段が 5 秒以上 | 63 | 40 / 41 | 40.7 / 38.7 | 0.942 | 15.06 / 12.73 | 0.397 / 0.358 | 0 / 1 |
| def で 10 秒以上か解けない | 101 | 62 / 62 | 39.7 / 39.1 | 0.979 | 5.84 / 5.38 | 0.157 / 0.148 | 1 / 1 |

## 根の段が 1 秒以上変わった組 (根の段の差の大きい順)

| 問題 | 組 | 種 | def (根 / 全体 / 状態) | w (根 / 全体 / 状態) |
|---|---|---|---|---|
| milo-v12-6-r2-40-1 | lcgproof | 1 | 54.5 / 300.0 / time_limit | 38.1 / 300.0 / time_limit |
| roll3000 | p58 | 2 | 23.0 / 30.1 / optimal | 9.2 / 25.8 / optimal |
| swath1 | p58 | 2 | 22.3 / 25.4 / optimal | 11.4 / 25.3 / optimal |
| swath1 | p58 | 1 | 16.7 / 25.9 / optimal | 6.6 / 13.9 / optimal |
| mas74 | p58 | 2 | 12.4 / 60.0 / time_limit | 3.7 / 60.0 / time_limit |
| h80x6320d | p58 | 2 | 41.3 / 46.2 / optimal | 32.7 / 34.0 / optimal |
| blp-ar98 | p58 | 2 | 34.1 / 60.0 / time_limit | 25.5 / 60.0 / time_limit |
| mc11 | p58 | 2 | 18.1 / 24.4 / optimal | 9.7 / 15.3 / optimal |
| 30n20b8 | p58 | 1 | 25.5 / 25.5 / optimal | 18.2 / 18.3 / optimal |
| milo-v12-6-r2-40-1 | lcgproof | 2 | 30.6 / 300.0 / time_limit | 23.5 / 300.0 / time_limit |
| neos-1456979 | p58 | 3 | 10.9 / 60.0 / time_limit | 4.8 / 60.0 / time_limit |
| blp-ar98 | p58 | 3 | 34.0 / 60.0 / time_limit | 28.0 / 60.0 / time_limit |
| neos-911970 | p58 | 1 | 9.5 / 60.0 / time_limit | 3.7 / 10.1 / optimal |
| neos-1456979 | p58 | 2 | 9.7 / 60.0 / time_limit | 5.7 / 60.0 / time_limit |
| mc11 | p58 | 3 | 24.1 / 34.2 / optimal | 20.1 / 24.2 / optimal |
| mas74 | p58 | 1 | 4.5 / 60.0 / time_limit | 0.9 / 60.0 / time_limit |
| mas74 | lcgproof | 1 | 6.7 / 91.8 / optimal | 3.2 / 80.9 / optimal |
| wachplan | lcgproof | 1 | 7.3 / 142.9 / optimal | 4.3 / 192.2 / optimal |
| roll3000 | p58 | 1 | 10.5 / 27.5 / optimal | 7.6 / 21.5 / optimal |
| mc11 | p58 | 1 | 14.9 / 19.7 / optimal | 12.1 / 15.4 / optimal |
| neos-1456979 | p58 | 1 | 12.0 / 60.0 / time_limit | 9.2 / 60.0 / time_limit |
| 30n20b8 | p58 | 3 | 20.4 / 26.2 / optimal | 17.6 / 17.7 / optimal |
| neos-3555904-turama | lcgproof | 2 | 65.8 / 300.0 / time_limit | 63.3 / 300.0 / time_limit |
| eil33-2 | p58 | 2 | 6.7 / 15.0 / optimal | 4.2 / 13.8 / optimal |
| ran14x18-disj-8 | p58 | 3 | 20.3 / 60.0 / time_limit | 17.9 / 60.0 / time_limit |
| cvs16r128-89 | p58 | 1 | 20.9 / 60.0 / time_limit | 18.4 / 60.0 / time_limit |
| eil33-2 | p58 | 3 | 7.5 / 16.3 / optimal | 5.2 / 16.2 / optimal |
| nu25-pr12 | p58 | 1 | 3.9 / 4.7 / optimal | 1.7 / 2.4 / optimal |
| eil33-2 | p58 | 1 | 7.2 / 16.5 / optimal | 5.2 / 14.8 / optimal |
| blp-ar98 | p58 | 1 | 40.2 / 60.0 / time_limit | 38.4 / 60.0 / time_limit |
| binkar10_1 | p58 | 2 | 3.6 / 7.7 / optimal | 2.0 / 7.3 / optimal |
| qiu | p58 | 3 | 4.1 / 11.6 / optimal | 2.6 / 9.0 / optimal |
| mas74 | lcgproof | 2 | 2.9 / 84.5 / optimal | 1.4 / 128.5 / optimal |
| nu25-pr12 | p58 | 2 | 3.2 / 3.7 / optimal | 2.0 / 2.8 / optimal |
| blend2 | p58 | 2 | 0.1 / 0.5 / optimal | 1.3 / 1.7 / optimal |
| h80x6320d | p58 | 1 | 32.9 / 33.8 / optimal | 34.2 / 36.1 / optimal |
| 10teams | lcgproof | 1 | 0.2 / 4.1 / optimal | 1.9 / 4.1 / optimal |
| mas76 | lcgproof | 2 | 0.5 / 9.5 / optimal | 2.3 / 8.5 / optimal |
| binkar10_1 | p58 | 3 | 2.6 / 6.0 / optimal | 4.4 / 5.8 / optimal |
| 10teams | p58 | 1 | 0.3 / 4.2 / optimal | 2.2 / 4.8 / optimal |
| 10teams | lcgproof | 2 | 0.3 / 4.2 / optimal | 2.2 / 4.8 / optimal |
| 10teams | p58 | 2 | 0.3 / 4.2 / optimal | 2.4 / 4.3 / optimal |
| ran14x18-disj-8 | p58 | 1 | 24.3 / 60.0 / time_limit | 26.4 / 60.0 / time_limit |
| supportcase26 | p58 | 1 | 35.9 / 60.0 / time_limit | 38.1 / 60.0 / time_limit |
| 10teams | p58 | 3 | 0.3 / 4.9 / optimal | 2.7 / 3.8 / optimal |
| bnatt500 | lcgproof | 2 | 17.8 / 40.5 / infeasible | 20.5 / 46.1 / infeasible |
| supportcase26 | p58 | 2 | 42.9 / 60.0 / time_limit | 48.6 / 60.0 / time_limit |
| supportcase26 | p58 | 3 | 29.6 / 60.0 / time_limit | 39.8 / 60.0 / time_limit |
| roll3000 | p58 | 3 | 9.6 / 25.1 / optimal | 21.8 / 27.7 / optimal |
| mas74 | p58 | 3 | 1.7 / 60.0 / time_limit | 14.6 / 60.0 / time_limit |
| neos-911970 | p58 | 3 | 1.9 / 16.7 / optimal | 46.5 / 60.0 / time_limit |
