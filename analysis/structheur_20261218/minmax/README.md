# 優先順 5: min-max の目的の二分 (FinV、2026-12-18)

結論: **ALNS-CP の近傍 15 (`ENOMOTO_MIP_ALNS_ARMS` の `z`、既定は切) として入れた。仕組みは動くが、turia では z ≤ T の解は 1 度も出ず、改善なし。**
toguru は structype の minmax の割合が 0 なので近傍を作らない。

## 中身

- `src/mip/minmaxbis.rs`: 型の判定 (目的に非零の係数がある列が z の 1 本だけで係数 > 0、かつ `structype::analyze(p).shares.minmax` > 0)。
  二分の状態は T = z* − f (z* − L)、L = max(根の下界, offset + c·lo_z)。z ≤ T の解が出れば f を保ち、出なければ半分にする (f の初期値 0.5)。
- `src/mip/alns_cp.rs`: 近傍 15 `minmax`。緩める列はランダム、UCB の重み `w[15]` に割合 s を入れる。
  サブ MIP の打ち切り値に T を渡す (目的が z の 1 列だけなので z ≤ T と同じ)。割合 0 の問題では近傍を作らない。
- ALNS-CP の枠の中で動くので、時間は ALNS-CP の予算の内。

## 最初の版: FJLCG の腕 (取り下げ)

HEAD5 の割り当ては FJLCG の腕 5 (文字 `y`) だった。4T・120 秒、種 1 (`*_c.*` は既定、`*_cm.*` は腕つき):

| 問題 | 既定 | 腕つき | 腕の回数 |
|---|---|---|---|
| toguru | 1621.86 / 1510.08 | 1622.52 / 1510.08 | 0 |
| turia | 106.56 / 44.62 | 122.72 / 44.44 | 0 |

PRECHAIN の FJ・Local-MIP のスレッドは根の終わり (turia 約 20 秒) で止まるので、腕は 1 回も回らない。1T では FJLCG のスレッド自体がない。
HEAD5 の了承を得て ALNS-CP に移し、FJLCG 側の変更は戻した。

## ALNS-CP の版: turia 600 秒、種 1 (`b_turia_t{1,4}_{def,z}.*`、def は `cd`、z は `cdz`)

| | 既定 | z つき | minmax の回数 / 当たり |
|---|---|---|---|
| 1T | 93.51 / 43.54 | 93.51 / 43.54 | 2 / 0 |
| 4T | 47.08 / 44.67 | 47.08 / 44.67 | 5 / 0 |

4T の目標値は 45.81 → 46.44 → 46.76 → 46.92 → 47.00 と、外れるたびに暫定解 47.08 へ寄った。
サブ MIP は 5〜9.5 万列を緩め、TimeLimit か Infeasible で終わる。ほかの ALNS-CP の近傍もすべて改善 0 回。
(120 秒の試し `a_*` では 1T の ALNS-CP は 0 回。)

## 正しさ (`ENOMOTO_MIP_ALNS_ARMS=cdz`)

- `fuzz_vbl.py` 2000 件 (目的 min z の形、種 20000〜) 1T・4T: 誤答 0 (`fuzz_minz.out`)。
- `analysis/lcgnbr_20261213/fuzz.sh cdz`: 誤答 0、REFBAD は既知の種 134 だけ、cargo test 552 通過 (`fuzz_cdz.out`)。
