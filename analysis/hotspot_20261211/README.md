# HOTSPOT 段 1: 機械語の水準で速くできる所の調べ (2026-12-11、HEAD5 の依頼)

コードは変えていない (計測の台本と記録だけ)。どれを作るかは利用者が決める。11 月の調べ (`analysis/hotspot_20261122`) の続きで、
今回は「時間の上位の関数が、命令の水準で何に時間を使っているか (待ちか計算か、ベクトル化・境界検査・関数呼び出し)」を見た。

## 0. 結論 (候補と見込み。見込みは Amdahl の概算で、推測を含む)

結果を変えない (ビットで同じ・道筋が同じ) ものを先に並べる。

| # | 候補 | 何をするか | 効く問題と見込み (1 スレッド、全体の時間) | 道筋 |
|---|---|---|---|---|
| 1 | `0.5f64.powi(深さ)` の表引き | `__powidf2` (libm の繰り返し二乗、分岐の多いループ) を呼ばず、0.5^d (d ≤ 2000) の表を引く (2 の冪なので値はビットで同じ) | pk1 −13〜15% (`__powidf2` だけで 14.7%)、mas76 −2%、neos-911970 −0.6% | 同じ |
| 1b | (1 の続き) 待ち行列の Σ 0.5^深さ を差分で持つ | `lcg_bank_tick`・`alns_budget_frac`→`alns_rates`・`lcg_open_weight`・`adapt_tree_f` がノードごとに待ち行列の全ノードを足し直している (O(待ち行列)) | pk1 さらに −7% (`alns_rates` 4.0%・`lcg_open_weight` 3.2%) | 足す順が変わる (値がわずかに変わりうる) |
| 2 | `Domain::propagate_impl` の `self.impl_adj.clone()` をやめる | 外側のループのたびに `Arc` を写して捨てている (`lock incq`・`lock decq`)。`take()` して戻すか借りる形にすれば原子的な命令が 0 になる | mzzv42z 1T −4% (propagate_impl 12.2% の 31% が 2 命令の直後)、**4T の mzzv42z −10% 以上** (propagate_impl 19.6% の 68% が 2 命令の直後 = CPU 時間の 13%。スレッドの間で参照の数の行を取り合う) | 同じ |
| 3 | `chain_move_hash` の手の評価 (`gain`) | 評価のたびに `HashMap` に行ごとの変化を集め、`Vec` に写して行の番号で並べ替えている (`ENOMOTO_MIP_DETHASH`)。密な配列 + 触れた行の一覧 (+ u32 の並べ替え) にする | 30n20b8 −8〜10% (並べ替えだけで 11.0%、ほかに SipHash の計算)、4T の h80x6320d・mzzv42z の `chain_move_fast` (1.8〜6%) も同じ形か要確認 | 同じ (同じ順に足す) |
| 4 | `MirEval::efficacy` (CMIR の δ の候補ごとの効き目) | 計算型 (キャッシュのミス 0、除算の待ち)。(a) δ = d/2・d/4・d/8 の候補は a/δ = (a/d)·2^k がビットで同じなので、a/d を 1 度だけ計る (候補の 3/4 で除算 1 回を省く)、(b) `(fj−f0).max(0)/(1−f0)` は fj ≤ f0 なら 0 なので除算を飛ばす (選択で)、(c) 項ごとの `cj` を 4 本ずつ AVX2 で計って配列に置き、和は今と同じ順に 1 本ずつ足す | h80x6320d −5〜7% (base 14.1%・v3 8.7%)、timtab1・pk1・mas76 −1〜3% | 同じ |
| 5 | base の CPU 向けの `floor` | x86-64 の基本の版では `f64::floor` が libm の関数呼び出し (分岐の予測失敗率 6〜14%) | 配る wheel は v3 版を同梱済みで、v3 の機械では既に消えている。古い CPU 向けだけ: 熱い所 (efficacy・cmir_terms) を `#[target_feature(enable = "sse4.1")]` + 実行時の判定にすると h80x6320d −5% | 同じ |
| 6 | 双対証明 (`apply_dual_proofs`・`proof_absorb`) のデータの並び | 証明の項 `(usize, f64)` 16 バイトを、索引 u32 と値 f64 の別の配列にし、`proof_val_up`・`proof_val_lo` を 1 つの配列の組にする (帯域と行の数を減らす) | mas76 −3〜6% (2 関数で 25%)、pk1 −1〜2%。本筋は 11 月の記録の「証明の本数を減らす」(算法) | 同じ |
| 7 | カットプールの伝播 (`propagate_cut_pool_incr`・`cutpool_prop_cut`) | 項ごとに `self.lo[j]`・`self.up[j]` を別の配列から拾う (行がまたがる)。`[lo, up]` の組の配列にする | supportcase26 −3〜5% (2 関数で 19%) | 同じ |
| 8 | LU の FTRAN・置換 (`pair_r_u_permute(_tracked)`・`permute_out`・`u_transpose_sweep_track`) | 待ち型 (L1 のミス 10〜25/千命令)。疎な内積・撒き (`dense[i] += α v`) に毎回の境界検査。`col_perm` などを u32 にし、境界検査を外す (前もって長さを確かめる) | noswot・mzzv42z・physiciansched6-2 −1〜3%。SIMD の gather で内積を並べると足す順が変わる (道筋が変わる)。大きく縮めるには算法 (超疎の経路・`docs/lu_comparison_enomoto_vs_highs.md`) | 境界検査・u32 は同じ |
| 9 | 双対二段の本体 (`solve_slope_intercept_dual_impl`) | 1 つの関数に多くがインライン化され、待ち型 (L1 のミス 15〜23/千命令) に加えて**間接分岐の予測失敗率 40〜50%** (`match` の飛び先表)。どの `match` かは段 2 で調べる | 5〜15% の関数。見込みはまだ立てられない | ? |
| 10 | 計測の台本の OpenBLAS のスレッド | numpy (scipy-openblas) の待ちのスレッド `blas_thread_server` がプロセスの CPU の 0.5〜2.6% (短い求解では 11〜17%) を回し続ける。求解器のものではない | `OPENBLAS_NUM_THREADS=1` を台本で置けば、4T の計測で芯を取り合わない | 同じ |

ほかに、メモリ確保 (`_mi_page_malloc_zero` 0.6〜3.2%、`memmove` 1〜3%) は 11 月の記録のとおり作業域の使い回しの候補。

**作る順の勧め**: 1 (表引き) と 2 (Arc) は数行で、道筋が変わらず、効く問題の数字が大きい。3・4 がその次 (数十行)。6〜8 はデータの並びの
変更で手間が大きく、見込みは小さい。9 は段 2 で調べてから。

## 1. 版・道具・やり方

- 版: 枝の先端 ed257fe9c (作業用コピー `/home/user/es_hot`)。配る wheel と同じ最適化 (`CARGO_PROFILE_RELEASE_LTO=fat`・`CODEGEN_UNITS=1`、
  `scripts/build_dist_wheel.sh` と同じ) で **PGO なし**、`CARGO_PROFILE_RELEASE_DEBUG=line-tables-only`、`RUSTFLAGS="-C force-frame-pointers=yes"`
  (呼び出しの鎖と行番号のため。フレームポインタの分だけ数 % 遅い)。base (対象 CPU の指定なし) と v3 (`-Ctarget-cpu=x86-64-v3`、配る wheel の
  dual の片方と同じ) の 2 版。`pip install --target` で別々の所に入れ、`PYTHONPATH` で切り替えた。
- 機械: Intel Xeon @ 2.30GHz、4 芯の VM。**ハードウェアのカウンタがない** (perf stat の cycles・instructions・cache-misses・branch-misses が
  `<not supported>`)。perf (linux-tools 6.8.0-155) の `cpu-clock` の抽出 (499 Hz) で時間を取り、IPC・キャッシュ・分岐は valgrind 3.22 の
  cachegrind (`--cache-sim=yes --branch-sim=yes`) の模擬で代える。cachegrind の最終段 (LL) は機械の L3 の大きさで模擬され、L2 は模擬されない。
- 問題: P58 (`analysis/cbcimpl_20261029/probs.py`) から 10 問。LP が重い (mzzv42z・neos-911970・30n20b8・physiciansched6-2)、伝播
  (supportcase26)、カット (h80x6320d・timtab1)、衝突 (noswot)、双対証明 (mas76・pk1)。1 スレッド・種 1・60 秒。4 スレッドは 3 問。
- 台本 (計測用の作業コピーの根から):
  - `prof.sh 版 問題 秒 スレッド`: perf record → `out/<版>_<問題>_<スレッド>t.{self,children}.txt`・`result.json`
  - `agg.py 版 スレッド [上位]`: 上位の表 → `top_base_1t.md`・`top_v3_1t.md`・`top_base_4t.md`
  - `annot.py perf.data 記号`: 1 関数の熱い命令と元の行 → `out/annot/`
  - `asmstat.py _core.so 記号…`: 関数の機械語の形 (パック・スカラーの FP、除算、ymm、境界検査、呼び出し)
  - `cg.py 問題.mps ノード 秒` (cachegrind の下で回す駆動)、`cgfun.py 問題.cg`: 関数ごとのミスと予測失敗 → `out/cg_<問題>.md`
  - `dem.py`: Rust の v0 の記号を「型::関数」に縮める (11 月のもの)。
  - perf.data・cachegrind の出力・wheel はスクラッチに置き、コミットしない。

## 2. 関数ごとの時間 (自身の時間、プロセスの全標本に対する %、base、1 スレッド)

上位 20 の合計: 30n20b8 64%、h80x6320d 63%、mas76 60%、mzzv42z 66%、neos-911970 53%、noswot 71%、physiciansched6-2 61%、pk1 68%、
supportcase26 62%、timtab1 56%。問題ごとの上位 20 は `top_base_1t.md`。問題をまたいだ表 (どれかの問題で上位のもの):

| 関数 | 30n20b8 | h80x6320d | mas76 | mzzv42z | neos-911970 | noswot | physiciansched6-2 | pk1 | supportcase26 | timtab1 |
|---|---|---|---|---|---|---|---|---|---|---|
| 双対二段の本体 `solve_slope_intercept_dual_impl` | 9.8 | 10.8 | 4.9 | 6.5 | 10.9 | 12.0 | 14.2 | 4.3 | 2.4 | 6.6 |
| LU `pair_r_u_permute` |  |  | 1.9 |  | 1.8 | **16.7** |  | 3.0 |  |  |
| LU `pair_r_u_permute_tracked` | 3.3 | 5.1 |  | 8.7 | 6.1 |  | 8.4 |  | 1.8 | 7.6 |
| `__powidf2` (`f64::powi`) |  |  | 1.7 |  | 0.6 |  |  | **14.7** | 0.5 | 0.4 |
| `Solver::apply_dual_proofs` |  |  | **14.3** |  | 5.0 |  |  | 3.9 | 3.0 | 3.1 |
| `Solver::proof_absorb` |  |  | **10.6** |  | 3.1 |  |  | 4.0 | 2.9 | 2.9 |
| `MirEval::efficacy` | 2.6 | **14.1** | 5.8 | 1.0 | 1.9 | 0.4 | 1.4 | 6.4 | 2.8 | 4.7 |
| `floor` (libm) | 2.1 | 4.9 | 1.6 | 1.0 | 0.8 |  | 0.8 | 3.4 | 0.9 | 1.4 |
| `Solver::propagate_cut_pool_incr` |  |  | 0.5 |  |  |  |  |  | **13.7** | 2.4 |
| `Solver::cutpool_prop_cut` |  |  |  |  |  |  |  |  | 5.1 | 1.8 |
| `Domain::propagate_impl` | 3.0 | 0.8 | 0.7 | **12.2** | 2.0 | 0.3 | 1.6 | 4.4 | 8.0 | 1.1 |
| `Domain::update_activity_mark` | 2.1 | 0.6 | 1.9 | **11.5** | 1.1 | 0.2 | 0.9 | 1.0 | 3.4 | 0.6 |
| `chain_move_hash` の並べ替え | **11.0** | 0.8 | 0.8 | 1.3 | 0.4 |  | 1.4 |  |  |  |
| `Domain::analyze_multi_bumps` | 6.1 |  |  |  | 0.5 |  |  |  |  |  |
| `refresh_row` (双対二段) | 0.8 | 1.2 | 0.4 | 1.5 | 2.4 | 5.8 | 4.5 | 0.7 | 0.5 | 3.0 |
| `cuts::substitute` | 1.4 | 5.7 | 0.6 | 0.9 | 0.7 |  | 0.9 | 0.9 | 2.2 | 2.6 |
| `finish_cut_impl` | 5.1 | 1.1 | 0.6 | 1.2 | 0.7 |  | 2.1 | 0.3 |  | 0.3 |
| LU `permute_out` | 0.5 | 1.0 | 0.3 | 3.3 | 1.8 | 3.8 | 3.9 | 0.3 | 1.5 | 2.5 |
| `alns_rates` + `lcg_open_weight` |  |  | 1.3 |  | 0.3 |  |  | 7.2 |  |  |
| `_mi_page_malloc_zero` | 0.6 | 1.6 | 3.2 | 0.6 | 2.4 | 1.0 | 0.8 | 1.2 | 2.0 | 1.6 |
| `memmove` | 3.1 | 1.8 | 1.1 | 1.6 | 1.7 | 1.7 | 2.5 | 0.9 | 1.3 | 1.4 |
| `blas_thread_server` (numpy の OpenBLAS) | 0.6 | 1.1 | 2.6 | 1.7 | 0.6 | 0.6 | 1.9 | 0.6 | 0.5 | 0.7 |

- `__powidf2` の呼び出し元 (pk1): `lcg_bank_tick` 7.6%・`alns_budget_frac` 6.9%。どちらも待ち行列の全ノードの 0.5^深さ を毎ノード足す
  (`src/mip/solver.rs` の `lcg_open_weight`・`alns_rates`・`adapt_tree_f`・`snap_weight`)。指数が変数の `powi` は LLVM が `__powidf2` の
  呼び出しにする (指数の 2 進の桁ごとのループ)。pk1 は時間切れの問題で待ち行列が長くなるほど重くなる。
- 4 スレッド (`top_base_4t.md`): mzzv42z は `propagate_impl` 19.6%・`update_activity_mark` 7.5%・`lcg::Engine::run_under` 6.0%・
  `chain_move_fast` 6.0%。supportcase26 は `propagate_cut_pool_incr` 11.7%・`cutpool_prop_cut` 6.0%。h80x6320d は `efficacy` 10.0%・
  `analyze_multi_bumps` 9.2%・`run_under` 7.7%・`fj::do_move` 5.4%。並列の解探し (LCG・FJ・局所探索) が 1 スレッドより上に来る。

### base と v3 (1 スレッド、1 回ずつ)

| 問題 | base | v3 | 差 |
|---|---|---|---|
| 30n20b8 | 58.1 秒 (103 ノード) | 51.2 秒 (99) | −12% (道筋が少し違う) |
| h80x6320d | 30.9 秒 (99) | 24.8 秒 (99) | −20% |
| mas76 | 12.5 秒 (51471) | 11.3 秒 (51471) | −9% |
| mzzv42z | 19.6 秒 (0) | 21.4 秒 (0) | +9% (1 回だけ。根だけの問題で、揺れか要再計測) |
| neos-911970 | 59.6 秒 (22441) | 53.5 秒 (22441) | −10% |
| physiciansched6-2 | 17.7 秒 (0) | 16.9 秒 (0) | −4% |
| timtab1 | 47.2 秒 (25881) | 46.2 秒 (25881) | −2% |
| noswot・pk1・supportcase26 | 時間切れ | 時間切れ | ノード +1%・+1%・−5% |

v3 では `floor` が消え (命令 `roundsd`)、`efficacy` が 14.1% → 8.7% (h80x6320d)。双対証明・伝播・LU の割合はほとんど変わらない
(ベクトル化されない形のまま。§4)。配る wheel は v3 の版を同梱済み (`scripts/build_dist_wheel.sh`)。

## 3. 型の分け (cachegrind、base、1 スレッド、ノードの上限で止めた短い求解)

関数ごとの L1 データのミス (千命令あたり)・条件分岐の予測失敗 (千命令あたり・率)・間接分岐の予測失敗率。全部は `out/cg_<問題>.md`。
最終段 (LL) のミスはどの関数も 0.0〜0.1/千命令で、**データは L3 に収まっている (DRAM の待ちはない)**。「待ち型」は L1 を外して L2・L3 を
待つ形 (疎な索引で別の配列を拾う)。全体: L1 データのミス率 1.5〜2.8%、条件分岐の予測失敗率 3.3〜6.5%。

| 関数 | L1 ミス/千命令 | 条件分岐の失敗 | 間接分岐の失敗率 | 型 | 熱い命令 (perf annotate、`out/annot/`) |
|---|---|---|---|---|---|
| `efficacy` | 0.0〜0.1 | 0.3〜4 /千 (1〜6%) | — | **計算 (除算の待ち)** | `a / delta`・`/(1 − f0)` の除算 2 回と floor が項ごと。和 (`act`・`norm`) は 1 本の鎖。v3 は項 2 つずつ `vdivpd`・`vroundpd` (xmm) で、ymm は使わない |
| `floor` (libm) | 0.0 | 10〜24 /千 (6〜14%) | — | 分岐の失敗 | base だけ。v3 は 1 命令 |
| `__powidf2` | (小) | 指数の桁ごとの分岐 | — | 計算 (ループ) | `shr`・`jne` に 57% (指数の桁を回すループ) |
| `propagate_impl` | 1.1〜6.8 | 2〜10 /千 (1〜5%) | 0% | 計算寄り + **原子的な命令** | mzzv42z: `lock decq` の直後 20%・`lock incq` の直後 11% (`self.impl_adj.clone()` の Arc)。4T では 68% |
| `update_activity_mark` | 2.4〜7.3 | 3〜5 /千 | 0% | 中間 | 列の項 `(i, a)` を回し、行ごとの `min_act`・`max_act` を撒く |
| `propose_lower` | 0.0 | pk1 17 /千 (13%) | — | 分岐の失敗 | |
| `apply_dual_proofs` | 9.5〜12 | 5 /千 (3%) | 23〜29% | **待ち** | 証明の項 `(j, a)` の読み込みに 15% (2000 本 × 151 列 × 16 バイト ≈ 4.8 MB を流し読み)、`proof_val_up[j] − proof_val_lo[j]` を拾う |
| `proof_absorb` | 9〜10 | 4〜4.5 /千 (2%) | 0% | 待ち | `h.d += new`・`h.mark = stamp` の書き込み (証明ごとの構造体に散る) |
| `propagate_cut_pool_incr`・`cutpool_prop_cut` | 7.6〜18 | 1.7〜6.7 /千 (1〜4%) | 0〜68% | **待ち** | `self.lo[j]`・`self.up[j]` の拾い (17%・14%)、行の開始位置 |
| `chain_move_hash` | — | — | — | 計算 (並べ替え) | 時間の 9.7/11.0 が `sort_unstable_by_key` の中 (`(usize, f64)` の 16 バイトの組を動かす) |
| `substitute` | 4〜34 | 2〜14 /千 | 0〜11% | 待ち (大きい問題) | `vars.x[y]`・`vars.lo[k]` などの拾い |
| `lifted_flow_cover` | 1〜36 | 4〜20 /千 (2〜12%) | 4〜20% | 待ち + 分岐 | |
| 双対二段の本体 | 15〜23 | 4〜11 /千 | **40〜51%** | **待ち + 間接分岐** | `a_p[j] += rv * v`・`d[j] -= θ·a_p[j]` (疎な撒き)、`if a != 0.0` |
| `refresh_row` | 15〜18 | 4〜6 /千 | 0% | 待ち | `row_bounds.deviation(...)` の読み込みに 20% |
| LU `pair_r_u_permute(_tracked)` | 4〜17 | 5〜10 /千 | 0〜19% | **待ち** | 疎な内積 `v * dense[i]` と撒き `dense[i] += α v`、毎回の境界検査 (`cmp`・`jae`) |
| LU `permute_out` | 8〜25 | 0〜2 /千 | 0% | **待ち (撒き)** | `out[col_perm[s]] = v` を m 個すべて (疎でも密に回る)。`col_perm` は usize |
| LU `u_transpose_sweep_track(_live)` | 13〜18 | 1〜8 /千 | 0% | 待ち | |
| `memcpy`・`memset` | 14〜78 | — | — | 帯域 | 作業域の 0 埋め・写し |

(IPC は測れなかった。perf の時間と cachegrind の命令から CPI を見積もろうとしたが、valgrind の下では時間で決まる仕事の量が変わり、
同じ仕事にならなかったので載せない。)

## 4. ベクトル化と境界検査 (objdump、`asmstat.py`)

| 関数 | 命令 | パック FP (base / v3) | スカラー FP | ymm (v3) | 境界検査の呼び出し | 関数呼び出し |
|---|---|---|---|---|---|---|
| `efficacy` | 114 | 8 / 13 | 23 | 0 | 0 | base: floor を 2 か所で間接に呼ぶ |
| `apply_dual_proofs` | 4497 | 49 / 40 | 120 | 69 | 16 | exp 8、間接 52 |
| `proof_absorb` | 581 | 2 / 2 | 17 | 0 | 2 | |
| `propagate_impl` | 1832 | 42 / 33 | 120 | 0 | 39 | |
| `update_activity_mark` | 313 | 9 / 9 | 10 | 0 | 10 | |
| `propagate_cut_pool_incr` | 4014 | 46 / 44 | 101 | 10 | 24 | |
| `permute_out` | 289 | 22 / 15 | 23 | 0 | 5 | |
| `u_transpose_sweep_track` | 460 | 9 / 15 | 16 | 22 | 9 | |
| `push_scaled_dense` | 584 | 40 / 56 | 31 | 95 | 2 | |
| `finish_cut_impl` | 3905 | 146 / 240 | 176 | 320 | 14 | |

- 熱いループは**ほぼ全部スカラー**。LLVM が自動でベクトル化したのは密な配列の写し・拡大縮小 (`push_scaled_dense`・`finish_cut_impl` の一部) くらい。
  熱いループが疎な索引の拾い・撒き (gather/scatter) で、和の順を変えられない (Rust は浮動小数点の足す順を変えない) ため。
- v3 で ymm を使う所は熱い所ではない。`efficacy` は v3 で項 2 つずつ (xmm の `vdivpd`・`vroundpd`) になったが、和はスカラーのまま。
- 境界検査は熱いループの中に `cmp`・`jae` で残っている (LU の内積・撒き、伝播)。予測は当たるので 1 回は安いが、命令の 5〜10% を占め、
  ベクトル化も止める。前もって長さを確かめるか `get_unchecked` で外すと、LU・伝播で数 % (推測)。

## 5. 段 2 で見ること (作ると決まったら)

- 候補 1・2・3 は道筋が同じなので、ノード数・目的値が同じことを確かめた上で時間を比べる (P58 の 1T・4T)。
- 候補 9 (双対二段の本体の間接分岐 40〜50%): どの `match` が飛び先表になっているか (perf annotate の `jmp *`) を調べる。
- 4T の `lock` の付いた命令 (統計の原子的な数え上げ `lock incq 0x…(%rip)` が `set_bound` の中にもある) の取り合いを、4T の perf annotate で全関数について数える。

## 6. INCRAUDIT: 差分の更新で足りるのに毎回全部を計算し直している所 (2026-12-11、HEAD5 の追加の依頼。調べだけ、コードは変えない)

やり方: §2 の perf の標本 (base、1T 10 問・4T 3 問) を、`srcline.py` で元の行 (インライン展開の中の、このリポジトリの一番内側の行) ごとに数えた
(`out/srcline/<版>_<問題>_<スレッド>t.txt`。perf の srcline は番地にしか戻らなかったので、標本の番地を addr2line -i で戻した)。
その熱い行と、src/mip/ の「待ち行列・溜め場・行・列・節の全部を毎回回す」形の箇所 (`self.queue.iter()` 29 か所、活動量の作り直し、
`Arc` の写し、記録の当て直しなど) を突き合わせた。割合はプロセスの全標本に対する %。候補 1〜4 (powi・Arc・chain_move_hash・efficacy) は
HOTFIX4 で直したので除く (ただし 1 の「和を差分で持つ」は残り)。

**(i) = 差分にしても値がビットで同じ (整数の数え・集合・番号) → 結果を変えない直し。(ii) = 浮動小数の和の順が変わる → 道筋が変わりうる。**

| 順 | 箇所 | 今の形 | 食っている時間 (1T、4T は明記) | 型 | 差分の形 |
|---|---|---|---|---|---|
| 1 | 待ち行列の重み Σ 0.5^深さ (`alns_rates` solver.rs:38008、`lcg_open_weight` 25665、ほかに `adapt_tree_f`・`snap_weight`・`submipbank`) | ノードごとに待ち行列の全ノードを足し直す (O(待ち行列))。表引き (候補 1) の後も和のループが残る | pk1 7.2% (`alns_rates` 4.0・`lcg_open_weight` 3.2)、mas76 1.3%、neos-911970 0.3% | (ii) | **深さごとの整数の数え `cnt[d]` を待ち行列の出し入れで持ち、重みは深さの順に Σ cnt[d]·2^-d を足す** (O(深さの幅)、数えは整数なので差分のずれがたまらず、順が決まるので決定的)。さらに、和を 2^-2000 を単位にした固定小数点の多倍長 (u64 の 32 語) で正確に足して最後に 1 回だけ丸めれば、どんな順でも同じ値 (正しく丸めた値) になる。どちらも今の値 (待ち行列の順の和) とは丸めが違うので、速さと揺れの計測が要る。共有の待ち行列には既に差分の重み (`wsh`) がある |
| 2 | LU の手間の数え (`TickCell::add` lu.rs:4583、`add_tick`) | FTRAN・BTRAN・更新の中で手間を足すたびに原子的な `fetch_add` (lock xadd)。並列の FTRAN のための形 | noswot 4.7%、neos-911970 3.0%、physiciansched6-2 2.4%、timtab1 2.2%、30n20b8・h80x6320d 1% 前後 | (i) | 1 回の FTRAN・BTRAN の中は局所の u64 に足し、終わりに 1 回だけ `fetch_add` する (整数の和なので合計は同じ)。手間を途中で読む所 (期限の判定) があれば、その前に足し込む |
| 3 | 手間の時計 (`ticks::add` ticks.rs:194) | 足すたびにスレッド局所の配列 (`thread_local!`、cdylib なので `__tls_get_addr` を通る) を引く | noswot 3.1%、pk1 1.0%、neos-911970 0.9%、mas76 0.7% | (i) | 熱い所 (LU・伝播) では呼び手の局所の数えにためて、区切りで 1 回足す (2 と同じ。合計は同じ) |
| 4 | 衝突の節の最小化 (`analyze_multi_bumps` の `rec_minimize`・`to_lits`、domain.rs:2353・2409) | 候補の変更 k ごとに、組の集合 `set.range(e..k)` を走査して「同じ列・側でより新しい変更があるか」を探す (O(組)×O(理由))。`to_lits` は毎回 `BTreeMap` を作り直す | **4T の h80x6320d 3.8%** (2353 が 2.3、2409 が 1.5)、30n20b8 1T 1.6% (`analyze_multi_bumps` の自身の時間は 6.1%) | (i) | 列・側ごとの「組の中の最も新しい位置」の表を 1 度作って引く (集合の番号の比べだけなので同じ結果) |
| 5 | 保存した基底の行の番号の写し (`d2b_readd` の `RowEdit::retain_rows`、solver.rs:29549 ほか 4 か所) | ノードを開くたびに、ノードを作った時点 (epoch) からの行の追加・削除の記録を、保存した行数の長さの番号の列に 1 つずつ当てる (O(記録の数 × 行数)) | timtab1 1.4%、mas76 1.2%、neos-911970 0.5% | (i) | 記録の区間ごとの番号の写像を覚える (同じ epoch から開くノードが多い)、または削除の記録を「元の番号 → 今の番号」の累積の表にして O(行数) で引く。番号の計算なので同じ結果 |
| 6 | 打ち切りの下界 (`lower_bound_from_basis` slope_intercept_dual.rs:2580) | LP を目的の上限 (カットオフ) で打ち切るとき・共有の下界を上げるときに、BTRAN を 1 回と全部の列の被約費用を計り直す | neos-911970 3.5% (子を含む)、ほかは 0.3% 以下 | (ii) | 単体法が持っている双対・被約費用を使えば差分で済むが、ここは「新しく計った安全な下界」を返すための計り直しなので、値が変わる。速さだけなら呼ぶ回数 (共有の下界の `bound_every`) を減らす方が素直 |
| 7 | LP の解の行の活動量 (`row_activities_ref` mip_lp.rs:4479) | LP の解ごとに全部の行の A·x を計る (同じ解では 1 回にまとめてある) | neos-911970 0.8%、supportcase26 4T 0.7%、mas76 0.6%、timtab1 0.5% | (ii) | 基底の行のゆとり変数の値 (単体法が持つ) を使えば計らずに済むが、丸めが違う。小さいので後回し |
| 8 | カットプールの違反の判定 (`pool_violated` separation.rs:5569) | ノードごとに溜め場の全部のカットの活動量を LP 解で計る | pk1 3.3%、mas76 1.4% | — | LP 解はノードごとに多くの列が動くので、差分 (動いた列だけ) は効かない。速くするなら別の形 (違反しそうにないカットを飛ばす目安) で、この調べの外 |

**食っていない (直す価値なし)**: 待ち行列のほかの全走査 (solver.rs:9795・14818・15598・15625・24021・24883・27341・31445〜31663・36086・36320・
40062・41174・41304・41761、`tighten_by_open_nodes` など。どれも 64 ノードおき・再スタート・診断のときだけで、10 問のどの標本でも 0.2% 未満)、
活動量の作り直し (`Domain::recompute_activities`。作るときと全部を戻すときだけ)、全体の下界 (`global_lower_bound`。待ち行列は下界の順の
`BTreeSet` を持ち、最小は先頭を読むだけ)、含意の表への追加 (`add_implications`、mzzv42z 1.5% だが前処理のプロービングの中の push で、
`Arc::make_mut` の丸写しは起きていない)、`Domain::propagate_impl` の `self.bimpl.clone()` (候補 2 と同じ形だが、既定では `bimpl` が無い)。

**作る順の勧め**: 2・3 (手間の数えを局所にためる) は (i) で数行〜数十行、noswot・neos-911970・physiciansched6-2・timtab1 の LP の重い問題に
2〜8% 効く見込み。次に 4 (4T の h80x6320d 3.8%) と 5 (timtab1・mas76 1〜1.4%)。1 は効く問題 (pk1 7%) が大きいが (ii) なので、深さごとの
数え + 正確な和の形で作り、P58 で速さと揺れを測ってから。6〜8 は後回し。

### 6.1 直した箇所の一覧 (HOTFIX4・INCRAUDIT、2026-12-11。HEAD5 の方針「差分で足りる所は、効果が小さくても徹底的に減らす」)

型: (i) = 値がビットで同じ (既定にした)、(ii) = 浮動小数の和の順が変わる (既定で切の試作。P58 で速さと揺れを測ってから既定にする案)、
— = 直さない (理由を書く)。

| 場所 | 前の形 | 後の形 | 型 | 確かめ |
|---|---|---|---|---|
| `0.5f64.powi(n)` 27 か所 (solver.rs・lcg*.rs・rowsym.rs・prelcg.rs・submipbank.rs) | 指数が変数の `powi` → `__powidf2` (指数の桁ごとのループ) | `mip::half_pow`: 0.5^n (n ≤ 2048) の表を引く | (i) | 試験 `half_pow_matches_powi` (n = −40〜5000 と端の値をビットで比べる) |
| `Domain::propagate_impl` の含意の表 (domain.rs) | 外側のループごとに `self.impl_adj.clone()` (Arc の参照の数を原子的に増減) | 中身を指す参照で読む (`unsafe`、表を作り直す関数はこのループから呼ばれない) | (i) | `debug_assert`: ループの後も同じ表を指す |
| `chain_move_hash` の手の評価 `gain` (localmip.rs) | 評価ごとに `HashMap` に集め、`Vec` に写して組を並べ替え | 密な配列 + 触れた行の一覧 (行の番号だけを並べ替え)。同じ順に 0.0 から足す | (i) | — (足す順・値が同じことは作りから) |
| LU の手間 `add_tick` 23 か所 (lu.rs) | eta ・行ごとに `TickCell::add` (原子的な `fetch_add`) と `ticks::add` (スレッド局所の参照) | ループの中は局所の u64 にため、抜けた直後に 1 回足す。手間を途中で読む所 (`pair_r_u_permute_tracked` の `tick_b0` の差) より前で足し込む | (i) | 整数の和なので合計は同じ。途中で読む所の前で足すことを読んで確かめた |
| 衝突の節の最小化 `to_lits`・`rec_minimize` の覆いの判定 (domain.rs) | `to_lits` は毎回 `BTreeMap<(列, 側), 位置>` を作る。覆いの判定は組を `set.range(e..k)` で走査 | (列, 側, 位置) の順に並べた列を 1 度作り、最後の要素を取る・二分探索で引く | (i) | `debug_assert_eq!`: 前の走査と同じ判定 |
| 保存した基底の行の番号の写し (solver.rs `restore_node_basis`・`d2b_readd` ほか、5 か所のうち 4 か所) | ノードを開くたびに `row_log[epoch..]` を行数の長さの列に 1 つずつ当てる | `row_orig_map`: (epoch, 行数, 記録の長さ, 記録を空にした回数) の控えから返す。行の状態は写しで引く | (i) | `debug_assert`: 控えを返すとき、当て直した値と同じ (再スタートで記録を空にすると鍵が変わる) |
| `MirEval::efficacy` (cuts.rs、HOTFIX4 の候補 4) | 項ごとに a/δ・floor・`(fj − f0).max(0)/(1 − f0)` | (作ったが戻した) fj ≤ f0 で除算を飛ばす分岐は外れて遅く (h80x6320d +13%)、a/δ の控えも v3 で差なし | — | analysis/hotfix4_20261211/h80_variants.txt |
| 待ち行列の重み Σ0.5^深さ (`alns_rates`・`lcg_open_weight`・`adapt_tree_f`・`submipbank`・木の重みの判定 2 か所・`publish_tree_weight` の w) | ノードごと (など) に待ち行列の全部を f64 で足す | 試作 `ENOMOTO_MIP_QWEIGHT_EXACT=1`: `ExactWeight` (2^-2000 単位の 33 語の整数) を待ち行列の出し入れで差分に持ち、読むときに 1 回だけ正しく丸める (順によらず同じ値) | (ii) | 試験 `exact_weight_rounds_once`、`debug_assert`: 差分の和が全部の足し直しと同じ |
| カットオフの判定 (`ext_check` の `due`、slope_intercept_dual.rs) | 8 反復ごとに判定し、近道が使えない基底では BTRAN と全部の列の被約費用で下界を計り直す | 試作 `ENOMOTO_T_EXT_CUTOFF_EVERY` (既定 8 のまま) で間隔を変えられる | (ii) | 既定は同じ |
| 共有の待ち行列の重み `snap_weight`・`wsh` (4T) | 受け渡しのたびに SnapNode の列を f64 で足し、共有の重みを原子的な f64 で足し引き | 直さない (今回)。共有の重みは既に差分 (`wsh`) で、受け渡しの列は短い。正確な和にするなら `ExactWeight` を共有の待ち行列にも持たせる (錠の中) | — (ii) | — |
| `Domain::recompute_activities` (活動量の作り直し) | 定義域を作るとき・全部を戻すときに行の活動量を全部計り直す | 直さない: 差分の活動量にたまった丸めを消すための計り直しで、差分にすると値が変わり (ii)、ずれもたまる | — | 標本で 0.2% 未満 |
| `row_activities_ref` (LP 解の行の活動量、mip_lp.rs) | LP の解ごとに A·x を計る (同じ解では 1 回) | 直さない: 単体法の基底の行のゆとり変数の値を使う形はあるが丸めが違い (ii)、新しい解ごとに全部の行が変わる | — (ii) | 0.5〜0.8% |
| `pool_violated` (溜め場の違反の判定) | ノードごとに溜め場の全カットの活動量を LP 解で計る | 直さない: LP 解は多くの列が動くので差分は効かない | — | pk1 3.3% |
| `global_lower_bound` | — | 既に差分 (待ち行列は下界の順の `BTreeSet`、先頭を読む) | — | — |
| 診断のときだけ走る全走査 (`pool3_diag` の `note_current_lb`・`pool3_diag_line`、`tree4_trace`、`ln_log_queue`、`lcgp_line`、`cube_tick`・`cube_snap_tick`、MEMB の `diag_bytes`、デバッグ解の 9795) | 待ち行列を全部回す | 直さない: 既定で使わない診断で、既定の道筋では走らない | — | — |
| 既定で切の試作の全走査 (`nb5_quantile` (`NODESEL_BANDIT=5`)、`tc_open_tighten` (`TC` の `g`)、`tighten_by_open_nodes` (`RESTART_ROOT_CUTS` の `f`)) | 待ち行列の全部のノードの境界・下界を集める | 直さない: 既定で走らない。差分にするなら列ごとの多重集合を出し入れで持つ形になり、持つ手間が呼ぶ手間を上回る | — | — |

### 6.2 計測 (2026-12-11、analysis/hotfix4_20261211/)

- (i) の全部 (D) を直す前と比べた P58 × 種 1〜3: 1T 0.980 (解けた 127 → 128/174)、4T 0.966 (144 → 144)。summ_p58.txt・summ_focus.txt。
- (ii) の試作を D と比べた P58 × 種 1〜3 (summ_ii.txt):

| 試作 | 1T の時間比 (種 1・2・3) | 1T 解けた | 4T の時間比 (種 1・2・3) | 4T 解けた | 1.5 倍を超える差 | 判断 |
|---|---|---|---|---|---|---|
| `ENOMOTO_MIP_QWEIGHT_EXACT=1` | 0.997 (0.997・0.990・1.003) | 127 → 127 | 0.978 (0.968・0.973・0.992) | 144 → 144 | 5 組 (どれも 4T) | 既定にする案 (1T は 126 組中 125 組でノード数まで同じ) |
| `ENOMOTO_T_EXT_CUTOFF_EVERY=32` | 1.019 (1.009・1.021・1.025) | 127 → 125 | 0.988 (0.956・0.994・1.014) | 144 → 144 | 15 組 | 既定は 8 のまま |

### 6.3 `ENOMOTO_MIP_QWEIGHT_EXACT` の既定化 (2026-12-11、利用者の判断)

- 6.2 の結果から、`ENOMOTO_MIP_QWEIGHT_EXACT` を既定 (1) にした。`=0` で前の形に戻る。
- check_default は 6 問とも一致し、基準は変わらない (qw_check_default.out)。
- fuzz の一式 1T・4T は smallcoef を除いて bad 0。smallcoef は 1T 133・4T 138 で、前と同じ水準 (qw_fuzz.out)。
- P58 × 1T × 種 1 の 2 回で、解けた 46 問は全部同じ (../smallcoef_20261211/res_det_qw.jsonl)。
