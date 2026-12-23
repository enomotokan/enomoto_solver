# 手間の時計の数え漏れ (tick leak) と impl_seen の速さの直し (2026-12-23、HEAD5 の依頼)

## 1. 数え漏れの表 (469c6aa00)

- `ENOMOTO_MIP_WORKCOUNT_DIAG=1` で段ごとの cpu 秒と ticks を出し、比 (秒 / ticks を P58 の中央値で割ったもの) を見た (`tickleak_run.py`・`tickleak_ana.py` → `tickleak_table.md`、10 問、1T、300 秒)。
- 前処理で大きく数え漏れる: doon 3.64、neos-1456979 2.60、cvs 2.40、mzzv42z 2.32、dano3_5 1.69、bab2 1.49。
  P58 の前処理 (0.05 秒以上の 25 問) の比の中央値は 1.69 (`tickleak_pre.py` → `tickleak_pre_p58.jsonl`)。
- 木: irish 1.66 (木の区間だけなら 2.99)、doon 1.37、cvs 1.24、bab2 1.11。小さい問題は 1 以下。
- ROOTRESTART2 の 1T の決め (前処理 + 根の LP + 切除の ticks) を数え直しても、293 回の決めで向きが変わるのは 1 回 (eil33-2) だけ (`rr2_recount.py`)。

## 2. 前処理の perf

- 伝播は概ね正しく数えられている。漏れは LCG の探り (probe_sweep) の伝播以外の仕事:
  `impl_seen` (含意の対の集合) のハッシュ (doon で前処理の 26%)、probe_sweep 自身の時間 (その 86% は hashbrown の探り)、propose_*、enumerate_rows。
- TICKFILL `e`・PRELCG `w` ではほとんど変わらない。FIXHASH が原因でもない (FIXHASH 前の版も同じ比)。

## 3. impl_seen を U64Set にする直し

- `impl_seen` は (u32, u32) の対を入れて、あるかを見るだけ (回して中身を読むことはない)。
  対を `pair_key(min, max)` = 上位 32 ビットと下位 32 ビットに詰めた u64 にし、`crate::fixhash::U64Set`
  (SplitMix64 の最後の混ぜを 1 回かけるだけのハッシュ `MixU64Hasher`、種なしで決定的) に入れる。
  入るか・あるかの答えは前と同じなので、道筋は変わらない。対の数え方 (候補 T の上限) は触らない。
- 表を引かない形 (列ごとの隣の並びに直接持つ、`implseen_adj.patch`) も試したが、U64Set よりさらに 5% 以上は縮まなかった
  (doon 10.12 → 9.92、nw04 3.78 → 3.97、30n20b8 2.41 → 2.22 秒、`presolve_ab_adj.jsonl`) ので入れない。

### 3.1 前処理の秒 (`presolve_ab.py`、同じ台で前後を交互、ticks は全部の回で前後一致)

| 問題 | 前 (6f195d4d7) | U64Set | 回数 |
|---|---|---|---|
| neos-2746589-doon | 10.77 | 9.50 | 3 |
| nw04 | 5.56 | 4.48 | 3 |
| 30n20b8 | 4.07 | 3.15 | 3 |
| neos8 | 4.01 | 3.83 | 3 |
| neos-860300 | 3.62 | 3.60 | 3 |
| mzzv42z | 5.68 | 5.39 | 5 (3 回の版は揺れが大きく 6.11 → 6.90 の中央値、`presolve_ab_implseen.jsonl`。5 回ずつ測り直したのが `presolve_ab_mzzv42z.jsonl`) |

(平均。`presolve_ab_implseen.jsonl`・`presolve_ab_mzzv42z.jsonl`)

### 3.2 道筋の確かめ

- P58 1T 種 1 300 秒 (`p58_implseen_t1.jsonl`、`analysis/datalayout_20261223/ab.py`): 解き終わった 50 問は状態・ノード・目的値・ticks・lp_iters が全部一致。
  時間切れの 8 問 (gen-ip002・gen-ip054・assign1-5-8・blp-ar98・ran14x18-disj-8・supportcase26・bppc4-08・cvs16r128-89) は、
  少ない方のノード数の 8 割をノードの上限にして解き直し (`ab_nodelimit.py` → `p58_implseen_t1_nodelimit.jsonl`)、8 問とも ticks・lp_iters・目的値が一致。
- check_default: 6 問とも一致 (`implseen/check_default.out`)。
- fuzz 一式 (fuzzthreads_20261207/fuzz_default.sh) 1T・4T: 全部 bad 0 / mismatches 0 (`implseen/fuzz_t1.out`・`fuzz_t4.out`。refbad 1 は既知の基準側の失敗)。

## 4. 残り

- 手間の時計の直し (比を測り直してから。重みは今の重みと同じく PROP に対する 1 単位あたりの秒で合わせる)。
- irish の木 (メモリか漏れか、`perf` の記録は手元の scratch のみ)。
- propose_*・enumerate_rows のやり直しの無駄。
