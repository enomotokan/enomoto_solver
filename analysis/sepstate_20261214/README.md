# カットの分離まわりの状態を 1 か所にまとめる作り直し: 段 1 の調べと設計 (2026-12-14、HEAD5 の依頼・利用者の方針、GtSC)

目的は 2 つ。
- 保守性を上げる。
- 写しを作りやすくして、並列化・高速化の余地を作る。Gsd6 の根のカットの選び方の試しの並列化で、LP と分離器の状態の写しが数日規模になった。

段 1 ではコードは動かしていない。版は 9232cb6ea。

## 1. 調べ方

- `count.py`: `Solver` の構造体 (solver.rs 1205〜2790 行、フィールド 815 個) の各フィールドについて、`self.名前` などの出現をファイルごとに数える。
  `s.`・`sv.` なども数えるので、ほかの構造体の同名のフィールドも混じる。目安の数として扱う。
- `groups.py`: separation.rs が触るフィールド (147 個) を、使い方で 7 群に分けた表 `fields_sep.md` を作る。どの名前も群に入っているかを確かめる。
- 型の Clone・Send、消す時点、スレッドごとの状態 (thread_local)、写しの既存の仕組み (TreeSnapshot・裏のカット・選び方の試しの保存と戻し) は、コードを読んで確かめた。

## 2. 結果

### 2.1 群と出現数

| 群 | 個数 | separation.rs | solver.rs | ほか |
|---|---|---|---|---|
| A LP のカット行の付帯 (`cut_ids`・`cut_age`・`cut_norm`・`row_log` など、LP の行と並ぶ) | 16 | 117 | 84 | 2 |
| B カットプール (`cut_pool` と CSR の複製 `pool_idx/val/start`、`pool_age`・`pool_hash`・`cpp`・`learned2` など) | 19 | 119 | 175 | 9 |
| C 分離器の材料 (`clique_graph`・`vbounds`・`mcf_nets`・`sms_machines`・`ls_chains`・`cut_int`・`cost_norm` など。最初の分離で作り、後は主に読む) | 21 | 103 | 12 | 6 |
| D 選び方・適応の状態 (`cutsel_best`・`cutsel_factor`・`cutpar_*`・`sep_adapt`・`sl`・`tab_sig`・`tab_memo`・`face_off_loop` など。ラウンドごとに書く) | 29 | 174 | 26 | 0 |
| E 手間・数え・診断 (`tab_calls`・`face_secs`・`sep_par_cpu`・`*_stats`・`tdd`・`dcd` など) | 28 | 114 | 79 | 0 |
| F 根の流れ・再スタートの判定 (`early_restart`・`rr_*`・`root_lp_*`・`root_cut_lb`・`lzp` など。Solver に残す) | 17 | 60 | 133 | 31 |
| G Solver 全体で共有 (`p`・`params`・`dom`・`lp`・`incumbent`・`deadline`・`snap` など。Solver に残し、文脈として借りる) | 17 | 1043 | 6028 | 1775 |

- 分離の状態として移せるのは A〜E の 113 個で、separation.rs の出現は 627、solver.rs は 376。
- separation.rs の分離のコードの多く (791〜10570 行) は `impl Solver` のメソッドで、約 110 個ある。G の共有のもの (`p`・`params`・`lp`・`dom` など) を 1043 回使う。
  状態を 1 つの構造体に移すだけなら、`self.x` を `self.sep.x` に置き換える機械的な作業になる。
  分離器を Solver 抜きで (別のスレッドで) 呼べる形にするには、これらのメソッドを借りた文脈 (下の `SepCtx`) で書き直す必要があり、これが大きい。

### 2.2 消す時点

- 再スタートは新しい `Solver` を作る (solver.rs 40250 行付近で、外側の `lp`・`cut_pool`・`sep_rows_cache` などを先に捨てる)。
  A〜E のほとんどは、Solver の一生の間だけ持つ。
- 途中で消すもの:
  - D・E の多くは、根のカットのループの始めに置き直す (`sep_pass`・`sep_last_gain`・`face_off_loop` など)。
  - `local_cut_ids` は、ノードの処理の終わりに外す。
  - `sep_act_override` は、1 回使うと消す。
  - `extra_sep_rows` は、一時的に足して外す。
- A は LP の行と同じ並びなので、LP の行を足す・消すたびに一緒に動く (`add_cut_rows`・`delete_lp_rows`・`sync_cut_age`)。LP と別には写せない。

### 2.3 Clone と Send

- Clone できないもの: `SepRowsCache` と `CutPropState` (derive がない)、`LazyProbeState`、`TdDiag`。前の 2 つは中身が Vec・HashMap なので、derive を足せば済む。
  `SepAdapt`・`SepLearn`・`VarBounds`・`McfNetwork`・`sms::Machine`・`lscut::Chain`・`GenLazy`・`Pseudocost` は Clone 済み。
- Send でないもの: `Rc` を持つ 5 つ (`vbounds`・`vbounds_impl`・`vbounds_impl_tree`・`mcf_nets`・`sep_rows_cache` の中の行)。
  どれも作った後は読むだけなので、`Arc` にすれば Send になり、写しは参照の数を増やすだけで済む。
- `MipLp` は `Clone + Send` (lp_api.rs 9 行)。LP は今でも写せる。
- `Solver<'a, L>` は `p: &'a MipProblem` を借りる。まとめた構造体は借用を持たない形にする (`'static` で Send にできる)。

### 2.4 Solver の外にある分離の状態 (thread_local)

分離器の状態の一部は、Solver のフィールドではなくスレッドごとの領域にある。まとめた構造体を写しても、これは写らない。

- separation.rs (13 個): `PROBE_WORK`、`PROBE_CLIQUE_ROWS`、`PROBE_NADD_HIST`、`CLIQUE_AUTO_FIRST`、`CLQEXT_CAND_FRAC`、`OBJSTEP_LAST`、`CUTSEL_DENS_SCALE`、`LOSE6_2_PROBE_CAP_MULT`、`RSTLOOP_PREV_ROUNDS` など。
- cuts.rs (7 個): `CLQ_TAB`、`SUBST_POS`、`SNF_MARK` (作業領域)、`FC_STATS`、`GEN_PROF`、`GEN_REC` (数え) など。
- cutclq.rs: `CUR` (表) と `BANK` (手間の残高)。hnfcut.rs: `CUR`。
- cutconf.rs: `SECS`、`ACC`、`LGATE_CREDIT`、`EXT`、`MINE`。seplearn.rs: `SLT`、`SLK`。
- solver.rs: 裏のカットへの受け渡し (`CUT_JOB`、`BG_ROOT_*`、`BG_DSE_*`)。
- 並列の分離 (`sep_parallel_parts`) は、cutclq・hnfcut の表を `snapshot()` で取り、各スレッドで `Guard` で置き直している。ほかのものは持ち越していない。
  このうち作業領域は写す必要がない。手間の残高・適応の値 (`BANK`・`LGATE_CREDIT`・`CUTSEL_DENS_SCALE`・`PROBE_WORK` など) は、道筋に効くので移す対象になる。

### 2.5 今ある写しと作り直し

- 選び方の試し (`probe_cut_mode_r`、separation.rs 1764 行) は、試す前に次のものを手で保存し、終わりに戻している。
  - `rng`
  - `tab_memo`・`tab_memo_mode`・`tab_memo_stats`・`tab_calls`・`tab_tries` (5 個の組)
  - `face_secs`・`face_used`・`face_off_loop`・`sep_par_cpu`・`last_cut_lp_secs` (5 個の組)
  - `cutsel_best`・`cutsel_factor`
  - LP の反復の累計
  - thread_local の `PROBE_WORK`・`PROBE_CLIQUE_ROWS`・`PROBE_NADD_HIST`

  勝った側を戻すとき (`probe_restore`、`ProbeEnd`) も同じ組を受け渡す。過去に保存漏れで道筋がずれたことがある (noswot、注 1772 行)。
  `separate_face_split` が書くほかの状態 (`sl`・`sep_adapt`・`clique_auto`・`cut_clique_adj`・`zh_adapt_off`・`cutpar_*` など) は戻していない。
  これは試しの副作用が残る道として、まとめた後に確かめる (今の動きは変えない)。
- 裏のカット・ROOTRACE・OPTFACE の写しは、`TreeSnapshot` (問題・大域の境界・LP のカットの行・プールの係数 (Arc で共有)・擬似費用など) から `solve_worker` → `solve_with` で Solver を丸ごと作り直す。
  LP も一から作り、根の LP を受け渡した基底から解き直す。D・E の状態 (`cutsel_*`・`sep_adapt`・`sl` など) は写しに渡らず、写しは初めからやり直す。
- クリークの表は、前処理の表 (`p.pre.clique`、Arc) を使い回すので、写しでも作り直さない (既定のとき)。`vbounds`・`mcf_nets` などは写しごとに最初の分離で作り直す。

## 3. 設計の案

### 3.1 構造体

```rust
/// 分離器の状態 (D・E と C の書く部分)。借用を持たず Clone + Send
#[derive(Clone, Default)]
pub(super) struct SepState {
    pub(super) sel: SelState,      // cutsel_best・cutsel_factor・cutpar_ad・cutpar_w・zh_adapt_off・tab_sig・hcm_auto …
    pub(super) adapt: SepAdapt,    // 今の sep_adapt
    pub(super) learn: SepLearn,    // 今の sl
    pub(super) tab: TabState,      // tab_memo・tab_memo_mode・tab_memo_stats・tab_calls・tab_tries
    pub(super) face: FaceState,    // face_secs・face_used・face_off_loop・face_pts・face_ticks・last_cut_lp_secs・sep_par_cpu
    pub(super) round: RoundState,  // sep_pass・sep_last_gain・path_offset・lasso_round・cut_cont・cut_cont_p2 …
    pub(super) mats: SepMats,      // C: clique_graph (Arc)・cut_clique_adj・vbounds* (Arc)・mcf_nets (Arc)・sms_machines・ls_chains・cut_int・cut_imp・cost_norm …
    pub(super) stats: SepStats,    // E の数えと診断 (写しの数えを足し戻す add も持つ)
    pub(super) tls: SepTls,        // 2.4 の、道筋に効く thread_local の値 (BANK・LGATE_CREDIT・CUTSEL_DENS_SCALE・PROBE_WORK …)
}
/// LP のカット行の付帯 (A)。LP と同じ並びで動くので、LP と一緒に写す
#[derive(Clone, Default)]
pub(super) struct CutRows { ids, age, norm, next_id, merged, ts_ids, local_ids, dom_ids, … }
/// カットプール (B)。係数は今と同じく Arc で共有する (写しは並びの Vec と CSR の複製だけ)
#[derive(Clone, Default)]
pub(super) struct CutPool { rows, arena, age, hash, keys, nnz, prop, u, idx, val, start, nocap, lift, gct_lo, gct_up, cpp, learned2 … }
```

- `Solver` には `sep: SepState`・`crows: CutRows`・`cpool: CutPool` の 3 つを持たせる。F・G は Solver に残す。
- 写し: `(self.lp.clone(), self.sep.clone(), self.crows.clone(), self.cpool.clone())`。これで LP と分離器の状態を一度に写せる。
- 持ち帰り: 勝った写しの状態は、`std::mem::replace` で丸ごと入れ替える。
  数え (E) は、捨てる写しの分も `stats.add(&other.stats)` で足し戻すか、今の試しと同じく捨てるかを、項目ごとに今の動きに合わせて決める。
- 試し (`probe_cut_mode_r`・`probe_restore`・`ProbeEnd`) の手の保存と戻しは、`let keep = self.sep.clone()` と `self.sep = keep` に置き換える。
  ただし今の動きを変えないため、最初は今戻している項目だけを戻す形 (`SepState::restore_probe(&keep)`) にする。
  戻していない項目を戻すかは、道筋が変わる別の変更として後で決める。
- thread_local の移し替え: `SepTls` を `SepState` に持たせ、分離の入口で今のスレッドの値と入れ替え、出口で戻す。cutclq・hnfcut の `Guard` と同じ形にする。
  まず道筋に効く値だけを移し、作業領域と診断の数えはスレッドごとのままにする。

### 3.2 分離器を Solver 抜きで呼ぶ (並列の試しに要る段、任意)

- 写した `(LP, SepState, CutRows, CutPool)` を別のスレッドで回すには、`separate_face_split` などを `&mut Solver` から切り離す必要がある。
  そのため、借りた文脈 `SepCtx<'a> { p, params, glo, gup, lo, up, deadline, incumbent, snap, … }` と `&mut SepState`・`&mut L` を引数にとる形に移す。
  既存の `SepParCtx` (separation.rs 10708 行) が、その小さな手本になる。
- 対象は separation.rs の約 110 個のメソッドのうち、根の 1 ラウンドの分離から呼ばれる道 (`separate`・`separate_face_split`・tableau・経路集約・クリーク・c-MIR・zero-half など)。
  `time_up`・`fractional`・`prune_limit` などの小さな助けも、文脈の側に移す。
- 量が大きく、移す途中は Gzxc・Gsd6・FKBv の変更とぶつかり続けるので、3.1 が済んでから決める。

## 4. 高速化の見込み

- 選び方の試しの並列化 (Gsd6): 写し (3.1) と、Solver 抜きの分離 (3.2) の両方が要る。
  縮むのは試しの壁時計の一部で、2 つの選び方を並べると最大で半分。今の版の 4T の 2 問では、試しは roll3000 で 0.28 秒、qiu で 0.76 秒 (根の全体の 1 割未満)。
  大きな LP の問題 (rail507 1T では試しが数十秒、analysis/worse_dual2_20261212) では数十秒の単位で縮む見込みがある。問題によって効き目の差が大きい。
- 裏のカット・ROOTRACE の立ち上げを軽くする: 見込みは小さい。roll3000 4T では、写しを始めて (2.83 秒) から最初のラウンドの記録 (2.97 秒) まで 0.14 秒で、裏のカットの全体 (約 7 秒) の 2% ほど。
  qiu も同程度。LP と状態の写しで Solver の作り直しと根の LP の解き直しを省けるが、時間の上では「ほとんどない」。
  代わりに、写しが主の選び方・適応の状態を引き継げるようになる。これは道筋が変わる別の話で、試すなら印つきの試作にする。
- 重複している写し・作り直し: 時間の上では「ない」に近い。
  試しの保存と戻し (`tab_memo` の HashMap の写しなど) は、今も 1 回の試しに 1 度で小さい。`TreeSnapshot` はプールの係数を Arc で共有済み。
  保守の面では、手で並べた組 (5 個 + 5 個 + 2 個と thread_local 3 個) が 1 つの写しになり、保存漏れで道筋がずれる類の不具合がなくなる。
- Rc を Arc にする: 参照の数を数える分の手間が、わずかに増える。読むだけの所なので測れるほどではない見込み。段ごとの時間の比べで確かめる。

## 5. 移す順と時期の案 (段 2 以降)

どの段も、動きを一切変えない (名前の置き換えと入れ物の移し替えだけ)。各段で次を確かめてから push する。
- check_default が全部一致すること。
- 決定性 (同じ版で 2 回): P58 の 1T で、ノード数と目的値が全部一致すること。
- cargo test (push_checked の 1T と 4T の mip::)。
- fuzz の 1T・4T。

| 段 | 移すもの | ぶつかりやすい相手 | 時期 |
|---|---|---|---|
| 2a | E (手間・数え・診断、28 個) を `SepStats` に | ほぼなし (診断の行の書き換えだけ) | すぐ始められる |
| 2b | C (材料、21 個) を `SepMats` に。Rc 5 つを Arc に | FKBv の LAZYPROBE (`lzp` は F に残すので、直接はぶつからない見込み) | 2a の後 |
| 2c | D (選び方・適応、29 個) を `SepState` の `sel`・`tab`・`face`・`round` に。試しの手の保存と戻しを `restore_probe` に | Gzxc (CUTSEL_HSCORE a の既定化、`cutsel_*` と選びの所)・Gsd6 (試しの段階 1) | Gzxc の既定化が入った後。Gsd6 とは、試しの段階 1 をこの段の上に組むよう先にすり合わせる (Gsd6 が要るのはこの段) |
| 2d | thread_local のうち道筋に効く値を `SepTls` に | Gsd6 | 2c の後 |
| 2e | A (LP のカット行の付帯、16 個) を `CutRows` に、B (プール、19 個) を `CutPool` に | solver.rs の木の分離・プールの伝播 (solver.rs で 259 回)。FKBv の LAZYPROBE が プールを触るなら衝突 | ほかの分離の作業が落ち着いてから。最後 |
| 3 | `SepCtx` で分離器を Solver 抜きで呼ぶ形に (3.2) | separation.rs を触る全員 | 2 が済み、並列の試しで要ると決まってから |

- 1 段は 1〜2 コミットで、半日以内に push まで済ませる。長く分岐させない。
- 各段の始めに、Gzxc・Gsd6・FKBv にどのフィールドを動かすかを知らせる。置き換えは機械的なので、相手の作業中の差分とぶつかっても、相手の側で `self.x` を `self.sep.x` に読み替えれば済む。

## 6. 段 2a (2026-12-14): 手間・数え・診断の 28 個を `SepStats` (`Solver::sstat`) に

- 移したもの: E 群の 28 個 (`tab_calls`・`tab_tries`・`tab_memo_stats`・`face_secs`・`face_used`・`face_ticks`・`sep_par_cpu`・`gct_st`・
  `confcut_stats`・`nc_path_stats`・`nc_root_cnt`・`localcut_stats`・`d2_stats`・`d2b_adapt`・`tsd`・`tdd`・`dcd`・`dcut_stats`・
  `dcut_last_nnz`・`poolsel_stats`・`tc_pool_add`・`tc_pool_born`・`nra_age_tick`・`nca_cut_nnz`・`intvub_dumped`・`debug_x_done`・
  `bg_cut_rounds`・`confcut_node_added`)。
- `self.X` を `self.sstat.X` に置き換えただけ (separation.rs 114 か所、solver.rs 79 か所)。宣言と注は separation.rs の `SepStats` に移した。
- 初期値は、`tdd` (診断が入りのときだけ箱を作る) のほかは既定値。`#[derive(Default, Clone)]` にするため、`TdDiag`・`CutRec` に Clone を足した。

確かめ:
- 警告の数は前後とも 112。check_default は全部一致。
- 決定性 (`determ.py`・`cmp.py`、P58 1T 種 1 60 秒):
  - 段 2a の版を 2 回回すと、両方で解けた 42 問が全部一致した (状態・目的値・ノード数)。
  - 作り直し前の版 (f566f60f3 の親、作業木を分けてビルド) と比べても、両方で解けた 41 問が全部一致した。
  - 食い違いは neos-911970・pk1・timtab1 の 3 問で、どれも 60 秒ぎりぎりで時間切れか最適かが分かれただけ (解けた回のノード数の方が多い)。
- fuzz の一式 (1T・4T、highspy 1.16.1) は 22 本とも bad 0 (fuzz_tiny の REFBAD 134 は前から)。
- cargo test (1T の全部と 4T の mip::) は push_checked.sh で回した。

## 7. 段 2b (2026-12-14): 分離器の材料の 21 個を `SepMats` (`Solver::smat`) に、Rc を Arc に

- 移したもの: C 群の 21 個 (`clique_graph`・`cut_clique_adj`・`lcgclq_graph`・`vbounds`・`vbounds_impl`・`vbounds_impl_tree`・`vb_impl_added`・
  `vb_impl_rootx`・`mcf_nets`・`mcf_fc`・`depdrop_aux`・`sms_machines`・`ls_chains`・`cut_int`・`cut_imp`・`cost_norm`・`sep_rows_cache`・
  `fc_network`・`tree_sep_fc`・`clique_auto`・`clique_sig`)。
- 置き換えた箇所: `self.X` (と `s.X`) を `self.smat.X` に。separation.rs 103、solver.rs 12、propagg.rs 4、lazyprobe.rs 1、objagg.rs 1。
- 初期化の式: 前の `Solver { .. }` の中のものと同じで、構造体の前の `let smat = SepMats { .. }` に移した。
  式が読むのは `p`・`params`・`snap` だけなので、値は変わらない。
- Rc を Arc に: `vbounds*`・`mcf_nets` と、`SepRowsCache` の `rows`・`integral` (`mcf_networks`・`sep_lp_rows` の戻りの型も)。
- Clone と Send: `SepMats`・`SepRowsCache` に Clone を足した。`SepStats`・`SepMats` が Send + Clone であることを、コンパイル時に確かめる (`const _`)。

確かめ:
- 警告の数は 112 のまま。check_default は全部一致。
- 決定性 (P58 1T 60 秒):
  - 2b の版の 2 回: 両方で解けた 43 問が全部一致した。食い違いはなし。
  - 2b の直前の版 (ab482399a) との比べ: 両方で解けた 42 問が全部一致した。食い違いは neos-911970 だけ (前の版は 17870 ノードで時間切れ、2b の版は 2 回とも 17607 ノードで最適)。
    neos-911970 は、2a の同じ版の 2 回でも「16654 ノードで時間切れ」と「17607 ノードで最適」に分かれた。経過時間で判断が変わる問題で、版の違いではない。
- fuzz の一式 (1T・4T) は 22 本とも bad 0。cargo test (1T の全部と 4T の mip::) は push_checked.sh で回した。

## 8. 段 2c (2026-12-18): 分離の選び方・適応の状態の 29 個を `SepState` (`Solver::sep`) に

- 土台: Gsd6 の 398b7b4ac (プローブの保存・戻しを `probe_begin`/`probe_pre`/`probe_post`/`probe_finish` と `ProbeRun` に分けたもの) と、Gzxc の au 71d95c440 が届いた後の a4b6679b4。
- 移したもの: D 群の 29 個 (`cutsel_best`・`cutsel_factor`・`cutpar_ad`・`cutpar_w`・`zh_adapt_off`・`sep_adapt`・`sl`・`tab_sig`・`tab_memo`・
  `tab_memo_mode`・`face_off_loop`・`face_pts`・`sep_pass`・`sep_last_gain`・`path_offset`・`lasso_round`・`hcm_auto`・`nc_rdec`・`nc_path_forced`・
  `nc_root_fp`・`confcut_fp`・`localcut_gfp`・`sep_local`・`sep_act_override`・`path_collect`・`dom_ready`・`last_cut_lp_secs`・`cut_cont`・`cut_cont_p2`)。
- 置き換えた箇所: `self.X` を `self.sep.X` に。separation.rs 174、solver.rs 26。
- 初期化: 2b と同じく構造体の前の `let sep = SepState { .. }` に移した (式は `p`・`params`・`snap` だけを読む)。
- プローブが保存して戻すものは変えていない (読む先が `self.sep.*`・`self.sstat.*` になっただけ)。
- `SepState` も Send + Clone であることをコンパイル時に確かめる。

確かめ:
- 警告の数は 112 のまま。check_default は全部一致。
- 決定性 (P58 1T 60 秒):
  - 2c の版の 2 回: 両方で解けた 44 問が全部一致した。食い違いはなし。
  - 2c の直前の版 (a4b6679b4) との比べ: 両方で解けた 43 問が全部一致した。食い違いは timtab1 だけ (前の版は 21798 ノードで時間切れ、2c の版は 25822 ノードで最適)。
    2a の比べでも出た、60 秒ぎりぎりの問題。
- fuzz の一式 (1T・4T) は 22 本とも bad 0 (fuzz_tiny の REFBAD 134 は前から)。cargo test (1T の全部と 4T の mip::) は push_checked.sh で回した。

## 9. 試作 `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` (2026-12-18、既定は切): 選び方の試しの後に分離の状態を全部戻す

ねらい: 選び方の試し (`ENOMOTO_MIP_CUTSEL_PROBE`) は、終わった後に一部の値しか戻していなかった (選びの値・乱数・tableau の記憶・面の頂点の勘定・LP の反復)。
`sl`・`sep_adapt`・`cutpar_*` などは試しの中で動いたまま残る。今の既定の道筋はこれをそのまま写している。この試作では、それらも全部試しの前の値に戻す。

- 値は `s` (または `1`) と `st` の 2 つ。
  - `s`: `SepState` をまるごと試しの前の値に戻す。
  - `st`: 統計の `SepStats` もまるごと戻す。
- KEEP で勝った側に戻すとき (`probe_restore`・resume) は、その側の終わりの状態をまるごと使う。
- thread_local に置いた状態は戻さない (段 2d で移す予定)。
- 印が切のときと `s` のとき、check_default は全部一致した。

結果 (P58、1T、種 1、60 秒。`allback/{def,s,st}.jsonl`):

| 形 | 解けた数 | def との比べ (両方で解けた問題) | 3 つとも解けた 41 問の時間の和 / shifted geo |
|---|---|---|---|
| def | 44 | — | 494.0 / 5.41 |
| `s` | 43 | 43 問一致。食い違いは timtab1 (def 56.4 秒で最適、`s` は時間切れ) だけ | 451.0 / 4.89 |
| `st` | 41 | 40 問一致。mas76 はノードが 51537 から 93227 に増えた。pk1・qiu・timtab1 は時間切れ | 545.3 / 5.74 |

- `s` は timtab1 を除いてノード数まで def と同じだった。
  - 時間の和の差は、回ごとのばらつきとみる (ノード数が同じ問題で出ている)。
  - SepState の、試しの中で動いて戻されていなかった値は、この組では道筋にほとんど効いていない。
  - 既定にしても今の道筋はほぼ変わらない。そのぶん、直して得られるものも見えない。
- `st` は道筋を変え、悪くした。統計として分けた E 群 (`SepStats`) にも、判断に使われている値がある。候補は次の 6 個。
  - `nc_root_cnt`・`nca_cut_nnz`・`d2b_adapt`・`dcut_last_nnz`・`nra_age_tick`・`confcut_node_added`
  - 以後の段では、これらを状態の側 (`SepState`) に移すのがよい。統計を戻すかどうかで道筋が変わらないようにするため。

## 10. 段 2d (2026-12-18): 判断に使う統計の 6 個と、求解の中で閉じた thread_local の 8 個を `SepState` に

### 2d-1: `SepStats` から `SepState` へ 6 個

- 9 節の `st` で、統計を戻すと道筋が変わることが分かった。統計の群に入れていたが、判断に使われている値を、状態の側に移す。
- 移したもの: `nc_root_cnt`・`nca_cut_nnz`・`d2b_adapt`・`dcut_last_nnz`・`nra_age_tick`・`confcut_node_added`。
- 置き換えた箇所: `self.sstat.X` を `self.sep.X` に (separation.rs 12、solver.rs 22)。初期値は前と同じ既定値。

### 2d-2: thread_local の 8 個を `SepTls` (`SepState::tls`) に

設計 (3.1 節) では「分離の入口で今のスレッドの値と入れ替え、出口で戻す」形を考えていた。しかし、thread_local には同じスレッドで動くほかの Solver と値を分け合っているものがある。
そういうものを Solver ごとに分けると、振る舞いが変わる。そこで、対象の 38 個 (separation.rs 25・cutclq 4・hnfcut 1・cutconf 5・seplearn 3) を 1 つずつ読み、次の 4 つに分けた。

| 分け | 名前 | 扱い |
|---|---|---|
| 1 つの Solver の求解の中で閉じていて、道筋に効く | `PROBE_WORK`・`PROBE_TK`・`PROBE_NO_FLAT_STOP`・`PROBE_CLIQUE_ROWS`・`CLQFB_LOOP`・`CLIQUE_SIG_S`・`PROBE_NADD_HIST`・`LOSE6_2_PROBE_CAP_MULT` | 今回 `SepTls` に移した |
| 同上。ただし Solver を持たない関数 (`sepprof::lap`・seplearn の足し込み) から触る | `LAST_TICKS`・seplearn の `SLT`・`SLK` | 移せるが、呼ぶ所 18 か所に `&mut self.sep` を通す配管が要る。値は 1 回の呼び出しの中の差としてしか使わないので、今回は見送った |
| 再スタートの後の求解に引き継ぐ | `CLIQUE_AUTO_FIRST`・`CLIQUE_SIG_FIRST`・`RSTLOOP_PREV_ROUNDS`・cutconf の `SECS`・`LGATE_CREDIT`・`EXT` | 単に移すと変わる。再スタートの Solver へ値を渡す仕組みが要る |
| 同じスレッドのサブ MIP と分け合う | `CLIQUE_FB_SECOND`・`CLQFB_HIST`・`CUT_EXTENDED`・`OBJSTEP_LAST`・cutclq の `BANK` | 移すと変わる (多くは試作の組み合わせのときだけ)。`BANK` は一度も戻さず、外の Solver・再スタート・サブ MIP・木で 1 つの残高を分け合う |
| 呼び出しの間だけの引数の代わり・作業領域・診断 | `AT_FACE`・`FINISH_ANY`・`CUTSEL_DENS_SCALE`・cutclq と hnfcut の `CUR`、`FINISH_WS`・cutconf の `ACC`、`PROF`・`INTVUB_CHECK`・`ROWSRC` など | 移す必要がない |

前提として確かめたこと:
- 再スタートは、同じスレッドで新しい Solver を作り直す。
- サブ MIP (RENS・RINS など) は、普通は同じスレッドで解く。外の根のループの途中で走るのは、試作の PRIMAL の `c`・SUBMIPBANK の `r`・BLOCKLNS だけ。
- 裏のカット・ROOTRACE・木のワーカー・並列の分離は、呼ぶたびに新しいスレッドを立てる。そのため thread_local は既定値から始まり、Solver ごとの既定値と同じになる。

- 試作 `ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK` は SepState の全部を戻すが、`tls` だけは今の値を保つ (thread_local のときと同じく戻さない)。
  `PROBE_WORK`・`PROBE_CLIQUE_ROWS`・`PROBE_NADD_HIST` は、比べの途中で増えた分を後で使うため。
- `probe_tk_over` は `Solver` のメソッドにした。`clq_r`・`probe_over` のクロージャは `&Self` を引数にとる形にした。

### 2d の確かめ (2d-1 と 2d-2 を合わせた版。既定化した ALLBACK `s` を取り込んだ後)

- ビルド: 警告 115 (取り込む前の基準と同じ)。
- check_default: 全部一致。`ENOMOTO_MIP_CUTSEL_PROBE_ALLBACK=s` (既定化の前に試した形) でも全部一致。
- 決定性 (`determ.py`、P58、1T、種 1、60 秒、同じ版を 2 回): 両方で解けた 38 問はノード数まで一致した。
  食い違いは 5 問 (eil33-2・mc11・pk1・qiu・roll3000) で、どれも片方は解け、片方は時間切れだった。
  解けた側も 54〜60 秒で、上限ぎりぎりの台の速さのぶれと見る (同じノード数 51537 の mas76 で、時間は 21.5 秒と 16.4 秒)。
  2c のときの 44 問すべて一致より少ないのは、今回の台が遅く、ぶれが大きかったため。道筋の違いの印 (両方で解けてノード数が違う問題) はない。
- fuzz 一式 (1T・4T): 22 本とも bad 0 (REFBAD 134 は既知の HiGHS 側)。
- cargo test は push_checked で (1T 全部・4T mip::)。
