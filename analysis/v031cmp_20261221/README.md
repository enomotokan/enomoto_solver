# v031cmp: PyPI の 0.3.1 と今の先端を比べる (利用者の依頼・HEAD5 2026-12-21、まとめ役 GtTw)

## 0. 何を比べるか

- 腕は 2 つで、どちらも印なしの既定。
  - `v031`: origin/main の `c515cc5d5a` (version 0.3.1 = 0.3.0 に対称性の探索の panic の直し da6d29486 だけを入れた版)。
    **PyPI からは取らない**。setup.sh がこのコミットを作業木 ../es_v031 に置いて build する (HEAD5 2026-12-21)。
  - `tip`: 枝 ccr-1beed81b-ex0uhq の `de6edc1eb6` (2026-12-21 の先端、OBJCLQ の objclq2.md 4.2・5 節の後)。
  - ハッシュは `cfg.py` に固定してある。
- 環境変数: ENOMOTO_ で始まる変数は全部外す。置くのは次だけ。
  - `ENOMOTO_T_MIP_SEED=1` (種 1)。
  - `ENOMOTO_MIP_THREADS=4` (4T のときだけ。ハーネスの run_worker と同じ)。
  - `OPENBLAS_NUM_THREADS=1`。
- 600 秒、種 1、1T と 4T。同じ (問題, T) の 2 腕は、同じ台で v031 → tip の順に続けて解く。
- 問題の組:
  - P58 (`analysis/rowsymh_20261210/p58.txt`) の 58 問。
  - coll2017 から選んだ問題 (`plan.py B`、選び方 B。HEAD5 2026-12-21。3 節)。

## 1. 分担

| 分担 | 中身 | 回数 | 担当 |
|---|---|---|---|
| `p58_t1_a` | P58 [0:29] 1T | 58 | GtTw |
| `p58_t1_b` | P58 [29:58] 1T | 58 | Jhri |
| `p58_t4_a` | P58 [0:29] 4T | 58 | FVQq |
| `p58_t4_b` | P58 [29:58] 4T | 58 | FVbj |
| `coll_t1_0` | coll2017 B 1T (28 問、約 5.5 時間) | 56 | GcYE |
| `coll_t1_1` | coll2017 B 1T (28 問、約 5.5 時間) | 56 | Ei45 |
| `coll_t1_2` | coll2017 B 1T (28 問、約 5.5 時間) | 56 | JCST |
| `coll_t4_0` | coll2017 B 4T (24 問、約 4.4 時間) | 48 | Gw2y |
| `coll_t4_1` | coll2017 B 4T (22 問、約 4.4 時間) | 44 | Fnaw |
| `coll_t4_2` | coll2017 B 4T (22 問、約 4.4 時間) | 44 | HJZ2 |

## 2. 手順 (各台で、リポジトリの根から)

1. 枝 ccr-1beed81b-ex0uhq を fetch・merge して、この置き場を読む。
2. `bash analysis/v031cmp_20261221/setup.sh`
   - `../es_v031` と `../es_tip` を detach で作り、それぞれ `cargo build --release` する。
   - そのあと `lib_core.so` を `python/enomoto_solver/_core<EXT_SUFFIX>` に写す。
   - 1 回 8 分ほどかかる。最後に `setup: OK` が出ること。
   - 計測中 (.git/measuring) なら止まる。
3. `python3 analysis/v031cmp_20261221/run.py <分担名>`
   - 結果は `analysis/v031cmp_20261221/res_<分担名>.jsonl`。
   - 始めに、2 つの作業木の版・.so・import の道・ハーネスの同一性・ほかの計測やビルドがないことを確かめる。
   - 止めても同じコマンドで続きから回る。
   - 計測中の印は run.py が置いて消す。
4. 区切りごとに、res_<分担名>.jsonl を `git add -f` してコミットし、計測していないときに push_checked で push する。
   - 計測中は build・cargo test・push をしない。
   - drop_caches は使わない。
5. 集計は `python3 analysis/v031cmp_20261221/summ.py`。
   - 出すもの: 食い違い・異常、解けた数、(秒+10) 幾何平均の比と 95% 区間、大きく変わった問題。

確かめたこと (GtTw の台):
- setup.sh が通った。
- flugpl 1T と p0201 4T で、2 腕とも最適で値が同じだった。
- 作業木の python/ から読んでいることを、行の `ver` 欄で確かめた。

## 3. coll2017 の選び方 (HEAD5 の決定は B)

`plan.py <A|B|C>` で選ぶ。元にするのは analysis/coll2017_20261219 の def (0.3.0 相当) と HiGHS 1.16.1 の 600 秒・種 1 の結果。

| 選び方 | 中身 | 1T | 4T |
|---|---|---|---|
| A | 指定どおり: def が解けない ∪ HiGHS が速い | 269 問・約 54 時間 | 228 問・約 46 時間 |
| B | def が解けず HiGHS か 0.2.1 は解けた ∪ HiGHS が (秒+10) で 1.5 倍以上速い | 84 問・約 17 時間 | 68 問・約 13 時間 |
| C | def が解けない ∪ HiGHS が 1.5 倍以上速い | 193 問・約 53 時間 | 164 問・約 45 時間 |

時間は 2 腕の見積りで、def の時間の 2 倍。
- 指定どおりの A は 1 台で数日かかる。
- 解けない問題の大半は、どのソルバーも解けていない。600 秒では両腕とも時間切れになりやすく、比べる材料になりにくい。
- そこで B を勧め、HEAD5 が B に決めた (2026-12-21)。
- 3 台への分け方: 見積りの重い問題から順に、いちばん軽い分担へ入れた。
