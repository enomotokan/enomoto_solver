# SUBLCG の 3 つの組の比べ (既定 / SUBLCG=1 / SUBLCG=rnal、12/12〜)

- 組:
  - def: 今の既定。
  - slc: `ENOMOTO_MIP_SUBLCG=1`。学んだ節の向きを直した後の、今の形。
  - rnal: `ENOMOTO_MIP_SUBLCG=rnal`。軽い腕つき。設計は analysis/sublcg_20261211/README.md の「軽い腕」。
- 作りは src c1057a58b。分担表 `shards.json` は `plan.py` が作り、`run.py` で回す。
- 集計は 2 つ:
  - `python analysis/primalset_20261211/summ.py analysis/sublcg3_20261212/res_s*.jsonl --base def_t4`
  - `python analysis/sublcg3_20261212/agg.py`
- 回した台: FK7C (Xeon 2.10GHz)、JMEY・FpGQ・JhRi (GATE) (Xeon 2.30GHz)。どれも 4 コア、16 GB。
  - 同じ問題の 3 つの組は、同じ分担の中で同じ台が続けて解いた。

## 種 1 (分担 0〜17、12/13)

### primalset 56 問、4T、600 秒

| 組 | 解あり | 最初の解 SGM | PI 平均 | PI 勝ち/負け (対 def) | 最終の主ギャップ平均 |
|---|---|---|---|---|---|
| def | 47 | 37.6 s | 0.5049 | — | 0.3655 |
| slc | 47 | 37.6 s | 0.4843 | 21/25 | 0.3707 |
| rnal | 46 | 38.4 s | 0.5090 | 16/29 | 0.4026 |

- 種 1 だけなので、1 問ずつの揺れが大きい。
  - 例: cryptanalysiskb128n5obj16 は slc だけが最適に着き、PI は 0.36 (ほかは 1.0)。
  - 例: satellites2-40 は def 0.845、slc 0.302、rnal 0.517。
- slc の PI 平均は def より良い。ただし勝ち負けの数では 21/25 で負けが多い。
- rnal は slc より悪い。PI が 0.02 以上悪い問題は neos-2746589-doon・neos-4413714-turia (rnal だけ最適に着かない)・momentum1 など。
- 解の有無が違う問題は 2 つ:
  - cryptanalysiskb128n5obj16: 解があるのは slc だけ。
  - ns1952667: 解があるのは def だけ。
- memory_limit で止まった回 (ほかは時間切れか最適):

  | 問題 | 止まった組 |
  |---|---|
  | ns1760995 | 3 つの組とも |
  | proteindesign121hz512p9 | 3 つの組とも |
  | s100 | slc・rnal |
  | neos-848589 | rnal |

  - neos-848589 は FK7C の台で rnal と slc を 1 回ずつ取り直した。最大 RSS は 6774 MB と 6745 MB でほぼ同じ。
    - 見張りの上限 (始めの MemAvailable + RSS) は回ごとに違い、6210 MB と 6791 MB だった。
    - slc の回も段階 3 の読みが 91 回あり、止まるかどうかは紙一重だった。軽い腕でメモリが増えたのではない。

### P58、60 秒 (時間比は (時間+1) の幾何平均、95% 区間)

| | slc/def | rnal/def | 解けた数 def / slc / rnal |
|---|---|---|---|
| 1T | 1.028 [0.986, 1.071] | 1.033 [0.982, 1.087] | 41 / 44 / 42 |
| 4T | 1.032 [0.971, 1.098] | 1.044 [0.987, 1.105] | 48 / 48 / 48 |

- 目的値の食い違いは 0、crash も 0。
- 直す前の版 (0f9384df0) の slc/def は 1T 1.066・4T 1.082 で、区間は 1 を含まなかった。今回はどちらも区間が 1 を含む。ただし種 1 だけの比べ。

### rnal の腕の選びと勝ち (種 1 の合計)

| 集合・呼び出し | 選んだ回数 heavy / fj / lm / chain | 勝ち heavy / fj / lm / chain |
|---|---|---|
| ps ALNS | 3928 / 92 / 167 / 142 | 148 / 0 / 14 / 1 |
| ps RENS | 59 / 15 / 0 / 0 | 5 / 0 / 0 / 0 |
| ps RINS | 33 / 0 / 0 / 0 | 10 / 0 / 0 / 0 |
| p58 ALNS | 2149 / 138 / 149 / 109 | 49 / 1 / 5 / 0 |
| p58 RENS | 75 / 23 / 1 / 0 | 34 / 0 / 0 / 0 |
| p58 RINS | 69 / 0 / 0 / 0 | 21 / 0 / 0 / 0 |

- 軽い腕が勝つのは稀だった。
  - 勝ち数は fj 1、lm 19、chain 1 で、heavy の 267 に比べて少ない。
  - 選ばれた回数は軽い腕の合計で 836 回で、全体の約 1 割。
- Thompson は heavy に寄ったが、軽い腕の試しの分だけ heavy の回数が減り、PI は slc より悪くなった。
- 見立て:
  - 軽い腕は今の形では、近傍の中を広く探す sub-MIP に勝てない。
  - lm だけは ALNS で少し勝つ。
