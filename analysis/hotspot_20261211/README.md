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
