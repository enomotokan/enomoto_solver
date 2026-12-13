# wasteaudit: コピー以外の計算の無駄の洗い出し (2026-12-13、HEAD5 の依頼・利用者の指示)

コピー・メモリ確保は FKBv (analysis/copyaudit_20261213) が見るので、ここでは扱わない。見る型は (1) 同じ計算のやり直し、(2) スレッドの無駄、
(3) 熱い所での安くない呼び出し、(4) 成果のない仕事。

## 0. 道具 (この台には perf がない)
- `gsample.sh <出力> <秒> <間隔> -- 命令...`: 命令を起動し、間隔ごとに gdb で全スレッドのスタックを取る (貧乏人のプロファイラ。1 回の取り出しに 0.3〜1 秒かかるので
  60〜100 標本の粗い見積り。gdb は止めている間だけ問題を止める)。py-spy (`--native`) は Python のスレッドしか取れず、当方の求解のスレッドが見えなかった。
- `gsum.py <出力>`: 待ち (futex・syscall など) でないスタックの、当方の一番深い関数と、含む割合を数える。`gctx.py <出力> <関数> [深さ]`: その関数の親の連なりを数える。
- 版 10a125185 (impabs の既定化の後)、1T・種 1・既定、90 秒 (mzzv42z は 60 秒)。

## 1. 1T の熱い関数 (当方の一番深い関数、忙しい標本に対する割合)

| 問題 (標本) | 上位 |
|---|---|
| mzzv42z (39) | LCG のプロービング `Engine::probe_sweep` の閉包 21%・`probe_sweep` 5%・`prelcg::probe_replace` 8%、`Domain::propagate_impl` 8%、LU の並べ替え (`pair_r_u_permute_tracked`・`permute_out`) 13% |
| nw04 (60) | **`separation::finish_cut_impl` 22%**、`Domain::update_activity_mark` 10%、`Fj::do_move` 10%、`Domain::tighten_le_row` 10%、`cuts::cmir_terms` 7% |
| swath1 (74) | `Domain::propagate_impl` 15%・`propose_lower` 12%・`propose_upper` 8%、経路集約 (`path_aggregation_highs`・`path_aggregation`) 11%、`cuts::substitute_with` 7% |
| neos-860300 (58) | `Domain::update_activity_mark` 17%、`finish_cut_impl` 7%、経路集約 5%、LU 5% |
| app1-2 (101) | `Domain::update_activity_mark` 19%・`propagate_impl` 18%・`propose_lower` 5%、経路集約 13%、LCG のプロービング 7%、LU の並べ替え 9% |

呼び出し元 (`gctx.py`):
- `update_activity_mark`: app1-2 で 8 + 6 + 4 標本のうち、LCG のプロービング (`lcg_probe` ← `probe_replace`、前処理の PRELCG P) の `set_bound`・`backtrack_to` が 14、
  根のカットのループの randomized_rounding (`propagate_rounding_from` の `backtrack_to`) が 4。neos-860300 も同じ形 (LCG のプロービング 7 / 10)。
- nw04 の `finish_cut_impl` (13 標本): **10 は `probe_cut_mode_r` ← `separate_face_split` (カットの選び方の比べ `ENOMOTO_MIP_CUTSEL_PROBE`、既定 `rate`)**、3 が根のカットのループ。
- LU の並べ替え (`pair_r_u_permute_tracked`): 単体法の FTRAN の中 (app1-2 で 8 / 9)。

## 2. 4T のスレッドの使われ方 (mzzv42z、46 標本、`mzzv42z_t4.gs`)

| 経過 (秒) | 忙しいスレッド | 中身 |
|---|---|---|
| 0〜19 | 4 / 4 | 前処理の側の FJ・Local-MIP と LCG のプロービング (`do_move`・`probe_sweep` など) |
| **20〜27** | **1 / 4** | 前処理の続き (`probe_replace`・`merge_parallel_rows`・`propagate_tag`)。ほかの 3 つは待ち |
| 28〜40 | 2〜5 | 根の LP (同時実行の内点法・尺度つきの写し) と根のカットのループ。木の作業スレッド (enomoto-0・2・3) は待ちのまま、主と LCG のスレッドだけが忙しい |

- 待ちはスピンでなく futex (CPU を食わない) なので、ロックの取り合いや空回りは見えない。無駄は「4T なのに 1〜2 本しか動かない区間」が長いこと (前処理の後半と根)。

## 3. 型 3 (熱い所の安くない呼び出し)
- 環境変数: `env_str!`・`env_def!`・`tunable!` はどれも呼び出し箇所ごとの `OnceLock` で、初回の後は原子的な読み 1 回。マクロを通らない `std::env::var` の直の読み
  30 か所もすべて `OnceLock` の中か、1 回だけ通る所 (MPS の読み・診断の書き出し) だった。熱い所での毎回の読みは見つからない。
- 時刻: 標本の葉に `clock_gettime` が neos-860300 で 4、app1-2 で 2 出た (ほかの 3 問は 0。1〜4% の粗い見積り)。呼び出し元は 2 つ:
  - `cuts::generate_cuts_impl` の `Instant::now()` (cuts.rs 3631 行の前後)。段ごとの時間の内訳 (`prof`、診断用) のための時刻だが、`prof` がないときも
    関数の入口で毎回読んでいた (経路集約から 1 回のカットの生成ごとに呼ばれる)。
  - LCG の `Engine::run_under_inner` の止めの閉包 (lcg.rs 2443 行の前後)。伝播の行ごとに呼ばれ、期限 (`deadline`) があると毎回 `Instant::now()` を読んでいた
    (壁時計の安全網 `wall_net` は前から 256 回に 1 回)。
  - 直し (830bee4e8、道筋を変えない): 前者は `prof` があるときだけ時刻を読む。後者は期限の時刻を 64 回に 1 回だけ読む (止まるのが高々 63 行遅れるだけ。
    期限で止まるのはもともと壁時計しだいなので決定的な道筋は変わらない。手間の予算と止めの合図は毎回見る)。確かめは 5 節。
  - ほかに単体法の DSE の重みの作り直し (`from_basis` の `is_cancelled` ← `run_under`) でも時刻を読むが、標本の葉には出なかった。
- ログの組み立て: 標本の葉に `fmt::format`・`alloc::fmt` は出なかった (5 問 330 標本で 0)。

## 5. 道筋を変えない直し (830bee4e8) の確かめ

合わせた版 0189f90c7 (直し入り) と、そこから 830bee4e8 だけを外した基準を、どちらもこの台で組み立てて比べた。

- check_default (`chkdef_waste.out`): 6 問とも基準と一致。
- 決定性 (P58、1T、種 1、60 秒、2 回ずつ、`p58_waste_new.jsonl`): 58 / 58 が一致。基準 (`p58_waste_base.jsonl`) も 58 / 58。
- 基準との道筋 (`cmp_base.py waste_new waste_base`、ノードの最初の LP の記録と解けた回のノード数): **58 / 58 が一致**。
  - 解けた数は直し入り 40・基準 41。違いは misc07 だけで、基準は 59.3・58.0 秒で解け、直し入りは 2 回とも 60 秒の時間切れ (道筋は同じで、
    60 秒の際にいる問題の速さのぶれ)。
  - 両方で解けた 40 問の時間の和は直し入り 425.7 秒・基準 418.2 秒 (+1.8%)。この差は台のぶれの幅で、P58 の和では速くなったとは言えない。
    時刻の読みは標本の 1〜4% (neos-860300・app1-2) の問題でしか見えず、P58 の 60 秒の和に出るほどの重さはない。
- fuzz の一式 (`fuzz_waste.out`、analysis/rootlp_iter_20261211/fuzz.sh、既定のまま 11 種 × 1T・4T): 誤答 0 (tiny の REFBAD 1 は既知の HiGHS 側の誤り)。
- cargo test は push の時に push_checked.sh で回す。

## 6. 4T の根の LP の内点法は並列に動いているか (HEAD5 の依頼、利用者の指示)

標本: 0189f90c7 (直し入り) を 4T・種 1・既定で解き、gdb で全スレッドのスタックを取った (`gsample.sh`、app1-2 100 秒・0.5 秒おき 98 標本、
neos-860300 60 秒・41 標本、ns1760995 230 秒・1 秒おき 147 標本)。集計は `gthreads.py` (スレッドの名前の組ごとの忙しい数と中身)。
この台のコアは 4。

### 6.1 根の LP の競争のスレッドの割り当て (mip_lp.rs の `solve_race_ext`)
- 4T では 二段解法 1 本 (`enomoto-mip-simplex`)・尺度つきの写し 1 本 (`enomoto-mip-scaled`、`ROOTLP_SCALE_RACE`)・内点法のプール 2 本
  (`enomoto-mip-ipm`、`threads - 2`) で、合わせて 4 本。これとは別に、根の LP の中の LCG (`ROOTLCG l`、スレッド `lcg`) が 1 本回り、始めのうちは
  FJ・Local-MIP (`enomoto` の組、`chain_move_fast`) も残っている。
- app1-2 (根の LP 1.2 秒、1187 反復)・neos-860300 (0.12 秒、320 反復) は単体法が先に終わり、内点法はほぼ標本に入らない (app1-2 で 1 標本、2 本とも忙しい)。
  内点法の重さが見えたのは ns1760995 だけ。

### 6.2 ns1760995 の競争の間 (標本の時刻 195〜231 秒、24 標本)
| 標本 | 忙しいスレッド (合計) | 内点法の 2 本の中身 |
|---|---|---|
| 195〜198 (3) | 5 (FJ 1・lcg 1・simplex 1・scaled 1・ipm 1) | 1 本が KKT・問題の写しを作る `new` (`solve_box_lp_scaled` の入口)、もう 1 本は待ち |
| 199〜203 (4) | 5〜6 | 記号分解の並べ替え: AMD と METIS を `rayon::join` で同時に回し、METIS の方が長く 1 本が待つ (199 は 2 本とも待ち) |
| 204〜231 (17) | 5 (lcg・simplex・scaled・ipm 2) | 数値分解 (multifrontal の部分木を並列、`run_seq`・`extend_add`・faer の gemm の microkernel) と前進・後退の代入 (`fwd_par`・`bwd_par`) を **2 本とも** 回している。うち 3 標本は 2 本とも `wait_until_cold` (区切りの待ち) |

- **分解の中の並列は効いている**: 数値分解と代入の標本 17 のうち 14 で 2 本とも忙しく、部分木の並列 (`IterProducer` の下の `run_seq`) と密な演算 (gemm) の
  両方が 2 本に散っている。部分木が小さくて逐次に落ちる・密な演算が 1 本で回る形は、この問題では見えない。
- **逐次の部分**: 入口の `new` (約 4 秒) と並べ替え (AMD ‖ METIS の長い方を待つ、約 4 秒) の間は 2 本のうち 1 本が遊ぶ。競争の 36 秒のうち約 8 秒。
- **コアの取り合い**: 競争の間はずっと 5 本 (始めは FJ も入れて 6 本) が 4 コアを取り合っている。内点法のプールの 2 本は、1 本あたりおよそ 4/5 コアしか
  取れていない。原因は、`threads - 2` の割り当てが根の LP の中の LCG のスレッド (と、まだ止まっていない FJ) を数えていないこと。

### 6.3 根の後の内点法 (interior rounding)
- neos-860300 の interior rounding の内点法は主のプール (`enomoto-0〜3`) で回り、分解は 3〜4 本が同時に忙しい (標本 14〜17)。並列は効いている。
- app1-2 の interior rounding の後半 (標本 62〜65) は `megiddo_push` (クロスオーバー) の `ftran_col` で、主の 1 本だけが忙しい (逐次)。この間ほかの 3 本が
  遊んでいるかは 7 節の段ごとの実測で数える。

### 6.4 直す案 (どれも道筋が変わりうるので報告だけ。4T の競争の勝ち負けは壁時計しだいなので、もともと決定的ではない)
1. 競争の割り当てに根の LP の中の LCG を数える: 4T で `ROOTLCG l` が回るときは、内点法のプールを `threads - 3` (= 1) にするか、LCG を競争の間だけ止める
   (LCG の取り分は手間で数えているので、止めても 1T の道筋は変わらない。4T の道筋は変わる)。どちらがよいかは ns1760995 のような内点法の勝つ問題と、
   LCG が根の LP の中で閉じる問題 (lcgproof) の両方で比べる必要がある。
2. FJ・Local-MIP を根の LP の競争が始まる前に止める (今は競争の始めの数秒に残っている。`FJKEEP` で止まるのは根の発見法の後)。
3. 内点法の入口の逐次: `new` (問題の写しと尺度) と並べ替えを重ねる (並べ替えは `A` の非零の形だけで決まるので、値の写しと同時に始められる)。
   METIS と AMD を同時に回す今の形では、METIS の側に 2 本目を回せない (`rayon::join` の片側が終わると、その本は待つだけ)。
