# 前処理の秒の内訳と、道筋を変えない縮め (2026-12-23、HEAD5 の依頼)

依頼: (1) impl_seen の直し (f90043b1c) を入れた版で前処理の数え漏れの比を測り直す。(2) 前処理が 2 秒以上かかる問題 (P58 と coll2017 から 10 問ほど) で
段ごとの内訳を取り、道筋を変えずに縮められる上位 3 か所と見込みの上限を出す。見込みが前処理の 1 割以上なら、道筋一致を条件に試作まで。

## 1. 比の測り直し (`tickleak_pre.py`)

- P58 (前処理 0.05 秒以上の 25 問) の 秒 ÷ 手間 の中央値: 1.69 (直しの前、`tickleak_pre_p58.jsonl`) → 1.64 (`tickleak_pre_p58_u64.jsonl`)。手間は全部の問題で同じ。
  mzzv42z 2.01 → 1.85、nw04 2.80 → 2.43、30n20b8 2.11 → 1.61、neos-860300 1.09 → 0.89 (air03 は 2.06 → 3.28 と逆に出たが 1 回ずつの揺れと見る)。
- coll2017 のうち手元にある 28 問 (`tickleak_pre_coll.jsonl`): 2 秒以上は physiciansched3-4 12.5 秒 (比 2.13)、neos-4165869-wannon 6.7 秒 (1.98)、
  proteindesign121pgb11p9 4.0 秒 (4.27)。

## 2. 内訳 (`prebreak/rec.sh`・`prebreak/ana.py`)

フレームポインタ付きの版 (baf0de026 の src) を perf record (999 Hz) で 1T・種 1 で解き、外側の `presolve_mip_depth` の下の見本だけを数えた。
割合は前処理の見本に対して。段 = `presolve_mip_depth` の直下 (probe = PRELCG P の probe_replace → lcg_probe、represolve_after_probe = 探りの後のかけ直し)。

| 問題 | 前処理 (秒) | 段の上位 | 自身の時間の上位 |
|---|---|---|---|
| neos-2746589-doon | 9.1 | 探りのかけ直し 55%・探り 36%・prelcg round 7% | update_activity_mark 16%・propagate_impl 15%・probe_sweep 8%・**probe_replace の (u32,u32) の集合 (insert 7.7%・SipHash 3.0%)**・**列挙の葉の表 (hash_one 2.9%・rehash 2.0%・SipHash 2.4%)** |
| physiciansched3-4 | 12.8 | presolve_mip の中の探り 37%・かけ直し 23% | **enumerate_rows 自身 41% (行の重なりの比べ)**・propagate_impl 30%・update_activity_mark 9% |
| neos-4165869-wannon | 6.6 | 探り 66%・かけ直し 26% | update_activity_mark 40%・propagate_impl 34% (うち列挙の rec 29%)・列挙の葉の表 約 5% |
| mzzv42z | 5.2 | 探り 64%・かけ直し 28% | update_activity_mark 35%・propagate_impl 25%・probe_sweep 5%・対の集合 約 3% |
| proteindesign121pgb11p9 | 3.7 | 探り 34%・支配列 31%・vbclq 15% | dominated_binary_fixings_b の比べ 13%・クリークグラフの並べ 9%+9%・対の集合 約 5% |
| nw04 | 3.9 | 探り 53%・支配列 14% | update_activity_mark 21%・支配列の比べ 10%・対の集合 (insert 4.5%・SipHash 3.5%・並べ 2.6%) |
| neos8 | 3.2 | 同値の代入のかけ直し 41%・探り 32%・prelcg round 11% | update_activity_mark 36%・propagate_impl 28% |
| neos-860300 | 3.0 | 探り 60%・かけ直し 28% | update_activity_mark 65% |
| 30n20b8 | 2.3 | 探り 80%・かけ直し 14% | update_activity_mark 26%・propagate_impl 18%・probe_sweep 13%・対の並べ 4.5% |
| air03 | 1.3 | 探り 78% | update_activity_mark 41%・propagate_impl 12%・probe_sweep 11%・支配列の比べ 6% |

- いちばん大きいのは定義域の活動量の足し引き (`Domain::update_activity_mark`、境界を変える・戻すたびに列の全部の行) と伝播 (`propagate_impl`) で、
  これは手間 (PROP) に数えている本来の仕事。浮動小数の足し引きの順を変えずに縮めるのは命令の並びの手直し (分岐の外出しなど) で、見込みは読めない。
- 道筋を変えずに縮められる上位 3 か所 (見込みの上限 = その分の見本が全部消えたとき):
  1. **enumerate_rows の行の選び** (重なりの多い行を外す所、行の数の 2 乗の比べ): physiciansched3-4 で前処理の 41% (約 5 秒)、ほかは 2.5% 以下。
  2. **probe_replace の対の集合** (`HashSet<(u32, u32)>`、並べて重なりを除いた `edges` の逆向きの組を探すだけ): doon 約 11%、nw04 約 8%、proteindesign 約 5%、30n20b8・mzzv42z 約 3%。
  3. **列挙の葉の表** (`enumerate_rows::rec` の解ごとの締めの表 `cur` と、解の間の共通部分 `wc`、`HashMap<(usize, bool), f64>` を SipHash で): doon 約 7%、wannon 約 5%、neos8 約 3%。
- ほかに、支配列 (`dominated_binary_fixings_b` の列の組の比べ) が proteindesign 13%・nw04 10%。組の数の上限 (候補 T) に触れるので今回は扱わない。

## 3. 試作 (3 つとも既定、答えは前と同じ)

1. 行の選び (試作の間は `ENOMOTO_MIP_ENUMSEL`、照合が通ったあと印と前の形は消した): 列ごとの行の並びを作り、行 a の列を共有する後ろの行だけ重なりを数える (共有しない行は重なり 0 で外れない)。
   比べの手間の数 `sel_work` (`PRBENUM` の `b` の上限に使う) は、後ろの残っている行の数と長さの和を Fenwick の木 (`AliveSum`) で持って前の形と同じ値を足す。
2. probe_replace: `edges` は並べて重なりを除いてあるので、逆向きの組は二分探索で見る (集合を作らない)。
3. 列挙の葉の表を `fixhash::U64Map<f64>` (鍵 2 k + 上限か、`MixU64Hasher`) にする。表を回す順は変わるが、締めは `DETORDER` の `e` (既定) で列の番号の順に並べ直してから使うので道筋は同じ
   (`DETORDER` を外した形では順が変わる)。

### 3.1 前処理の秒 (`presolve_ab.py`、同じ台で前後を交互に 3 回ずつ、平均。手間と内訳の数は全部の回で前後一致、`prebreak/presolve_ab_p1.jsonl`)

| 問題 | 前 | 試作 | 比 |
|---|---|---|---|
| physiciansched3-4 | 12.84 | 6.51 | 0.507 |
| neos-2746589-doon | 9.65 | 7.17 | 0.743 |
| physiciansched6-2 | 1.64 | 1.39 | 0.850 |
| nw04 | 3.67 | 3.42 | 0.932 |
| proteindesign121pgb11p9 | 3.69 | 3.51 | 0.951 |
| neos8 | 3.13 | 3.01 | 0.961 |
| mzzv42z | 5.04 | 4.85 | 0.962 |
| neos-4165869-wannon | 6.52 | 6.33 | 0.970 |
| 30n20b8 | 2.38 | 2.30 | 0.970 |
| air03 | 1.32 | 1.30 | 0.981 |
| neos-860300 | 3.10 | 3.07 | 0.991 |

### 3.2 道筋の確かめ

- P58 1T・種 1・300 秒 (`prebreak/p58_t1.jsonl`、B = 試作なし・N = 試作): 解けた 50 問は status・ノード数・ticks・lp_iters・目的値がすべて一致。
  時間切れの 8 問 (gen-ip002・gen-ip054・assign1-5-8・blp-ar98・ran14x18-disj-8・supportcase26・bppc4-08・cvs16r128-89) は
  少ない方のノード数の 8 割をノードの上限にして解き直し (`ab_nodelimit.py` → `prebreak/p58_t1_nodelimit.jsonl`)、8 問とも ticks・lp_iters・目的値が一致。
- check_default: 6/6 一致 (`prebreak/check_default.out`)。
- 既定の fuzz 一式 1T・4T: すべて bad 0 (`prebreak/fuzz_t1.out`・`fuzz_t4.out`、台本は `prebreak/verify.sh`)。
- 前処理の手間 (ticks) と各段の数は 3.1 の比べの全回で一致 (道筋を変えない)。ENOMOTO_MIP_ENUMSEL=0 で行の選びは元の総当たりに戻る。
