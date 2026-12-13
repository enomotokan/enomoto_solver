# 大域的な情報の共有の洗い直し (GLOBALAUDIT の続き、2026-12-13)

HEAD5 の依頼 (利用者の指示「大域的な情報はなるべく共有すべき」) による洗い直しです。前回の洗い出しは analysis/globalaudit_20261124 で、その A1・A2・C1 は GLOBALFIX `abc` として既定に入っています (domain.rs:330)。
今回は、その後に増えた LCG の探索役 (PRELCG・ROOTLCG・LCGTHREAD・LCGBANK・FJLCG・SUBLCG)、PRECHAIN・CLRSYM・POOLSHARE・TAINTSOL を含めて、枝の先端 (71eaa64e2) で読み直しました。

- 読み方: 読むだけの手伝い 3 本 (LCG の探索役 / 木・スレッド・再スタート・前処理 / サブ MIP・FJ・Local-MIP) に分けて読ませ、正しさに関わる指摘はコードで確かめました。
  - 行番号は 71eaa64e2 の時点のものです (S = src/mip/solver.rs)。
  - 手伝いの言い分のうち確かめていないものには「(未確かめ)」を付けました。
- 「既定」は、環境変数を付けないときの振る舞いです。

## 1. 表 (情報の種類 × 持ち主)

升の書き方: → は渡す向き、「写す」は値を写して渡す、「共有」は同じものを読む、括弧は既定では働かない試作です。

### 1.1 暫定解と打ち切り値

| 持ち主 | 受け取り | 渡し |
|---|---|---|
| 前処理 | PRECHAIN L で FJ・Local-MIP の解 (prelcg.rs:1098) | 開始解の経路へ (sideflow・TPRE) |
| 主の木 | 共有の最良値を毎回読む (`prune_limit`、S:11567) | `try_incumbent` → 共有 (`publish`) |
| 木の従 | 同じ (共有の最良値は即時)。解そのものは主の受信箱へ (S:12147-12152) | 受信箱 → 主が `take_inbox` (S:40797) |
| ROOTLCG・LCGBANK (`hy_lcg`) | `LcgHost::limit` = `prune_limit` を伝播のたびに読む (S:769-771) | 解 → `try_incumbent` (S:773-785) |
| LCGTHREAD | 打ち切り値を atomic で受け取る (lcgthread.rs:348-388) | 札 u つきの箱 → `lcgt_drain` (S:27354-27395) |
| PRELCG | 自分の解で `lim` (prelcg.rs:499-512) | 前処理の開始解 |
| FJLCG (既定は切) | 自分の最良だけ (fjlcg.rs:74-80) | 解だけ |
| SUBLCG (既定は切) | `hy_lcg` と同じ | 同じ |
| FJ のスレッド | 既定は「暫定解がある」の真偽だけ (S:16969)。解は LSBOOST `g` (既定は切) のときだけ | 解 → `fjl_box` (S:40311-40322、最初に受け付けた 1 つで止まり、古い解は捨てる) |
| T1PRIMAL | `Slice` の伝言ごとに木の暫定解 (t1primal.rs:409-420) | 解 |
| 解発見スレッド | 新しい Portfolio (S:18343-18385)。主の打ち切り値を見ない | 解 → `FIND_OUT` (S:18689) |
| サブ MIP | 始めの `prune_limit`。根のサブ MIP は `SubmipCtl.outer_best` で途中も読む (S:7322・11571)。並列のサブ MIP に新しい値を渡すのは `join_submips` の待ちの間だけ (S:39621-39626)。木の中のサブ MIP は `shared=None` (S:9298) | 最良の解 1 つだけ (heuristics.rs:2684-2692) |
| 再スタートの後 | `prune_limit` (共有の最良値・`orig_best` を含む、S:38970) と暫定解 | — |

### 1.2 大域的な境界・固定 (被約費用の固定を含む)

| 持ち主 | 受け取り | 渡し |
|---|---|---|
| 前処理 | CLRSYM の固定を最初に問題の境界へ (mod.rs:3713)。PRELCG の打ち切り値に依らない単位節 (R・F のとき prob の境界、ほかは `after_detect` で軌道に広げる、prelcg.rs:1791・2370-2414) | 木の始めの境界 |
| 主の木 | 共有の境界 (`sync_global_bounds`、64 ノードおき、S:41989)、GLOBALFIX `abc` (根の深さ 0・`reset_to_root` の伝播・長さ 1 の衝突) | 共有の境界 (同じ関数で書く) |
| 木の従 | 同じ | 同じ。終わるときの書き込みはない (→ 3 節 G1、試作 GSHARE `s`) |
| `hy_lcg` | 作るときの木の大域的な境界。走っている間の読み直しは LCGSHARE `b` (既定は切、S:13154-13165) | 長さ 1 の節 → `add_lit_conflict` → `tighten_global_k1` (GLOBALFIX `c`、S:36673-36690) |
| LCGTHREAD | 作るときだけ。読み直しの口がない (lcgthread.rs:70-72) | 同じ経路 (`add_lcg_clauses`) |
| PRELCG | 前処理の回りの間で `reset_domain` (prelcg.rs:1127) | 上の前処理の行。打ち切り値に依る単位節は FJ の境界だけ (prelcg.rs:1612・1856 → prechain::lcg_give) |
| FJ・Local-MIP・FJSUB・T1PRIMAL | 作るときの境界だけ。走っている間は受け取らない | — |
| サブ MIP | RENS・RINS・SUBFIX は節点の境界、局所分枝・proximity・mutation・二分・pool-LNS は大域的な境界 (heuristics.rs:4150・4192・4208・2827) | 返さない |
| 再スタートの後 | 大域的な境界が子の列の境界になる (S:38764-38772・38926) | — |

### 1.3 学んだ節 (衝突)・双対証明

| 持ち主 | 受け取り | 渡し |
|---|---|---|
| 主の木・従 | `sync_learned` (64 ノードおき、輪 20000 本、S:5371・36853)。リテラルの衝突は使われたときに送る (S:36524) | 同じ輪へ |
| `hy_lcg` | 木の節は LCGSHARE `c` (既定は切) だけ | 本物の 1-UIP・汚れなし・対称性の印なしだけを `Out.learned` に (lcg.rs:2830-2836)。木のプール (LCG の印) と K2 (札 Below(ku)) へ |
| LCGTHREAD | TREEGIVE・CLAUSELEN (既定は切) | 札 u つきで木のプールへ。u が木の上限より下の節は捨てる (S:27383-27389) |
| LCG の探索役どうし | なし (TREEGIVE は LCG の印の節を飛ばす、S:36727。KNOWREAD `e`・LCGSHARE `c` は既定は切) | — |
| PRELCG | 回りの間で節を残す (`retain_clauses`) | 0-1 の組 → `conflict_edges`。木のプールには既定で単位節だけ (S:12605-12611) |
| サブ MIP | HEURCL `s` (既定は切) で行として | 返さない (no-good も、subnogood は診断だけ、S:13360-13386) |
| 再スタートの後 | 捨てる (リテラルの衝突は LCG1 `k`、長さ 2 の節は LEARN2、どちらも既定は切。双対証明は運ばない、S:39141) | — |

### 1.4 クリーク・含意・同値

| 持ち主 | 受け取り | 渡し |
|---|---|---|
| 前処理 | — | `conflict_edges` (分離のクリークのグラフ・LCG の探索役・再スタートの等式)、`implied_bounds` (VB のカット・LCG)、EQUIV2 (代入) |
| 主の木の定義域 | 根の打ち切り値つきプロービングの含意・同値 (S:35465・35508・35584)。前処理の `conflict_edges` は LEARN2 `p` (既定は切) だけ | — |
| 再スタートの後 | `conflict_edges` (RSTLOOSE `i`、既定)。`implied_bounds` は `from_rows` で落ちる (IBCARRY は既定は切) | — |
| `from_rows` で作るサブ MIP (局所分枝・proximity) | `conflict_edges`・`implied_bounds` を落とす (heuristics.rs:4150・4192) | — |

### 1.5 カット

- 木のスレッドどうしは、`add_to_pool` で共有の輪に入れます (separation.rs:5540-5547)。POOLSHARE は係数の記憶を `Arc` で分けるだけで、新しい情報は運びません (S:2770-2774)。
- 再スタートの後へは、効いたカットを行にし (S:38624-38661)、プールは KNOWGUARD で選んで子のプールへ入れます (S:39016-39035)。
- サブ MIP へは SUBMIP_CUTS・`fc_submip` のときだけです。

### 1.6 対称性の生成元

- 木と再スタートの子は、それぞれ検出し直します。
- LCG の探索役は LCGSYM (既定は切) のときだけ使います。対称性の印の節は探索役の中に留め、外へは出しません (lcg.rs:2891-2928)。`solve_under` は対称性があると回りません (lcg.rs:2316-2318)。
- CLRSYM の固定は前処理の始めに入り、倉庫では sym の札が付きます (mod.rs:4584)。

### 1.7 目的の下界

- 木のスレッドどうしは、待ち行列の下界で共有します。
- OBJ_BISECT (既定は切) の「打ち切り値 t の下で実行不能」は `bisect_lb` になります (heuristics.rs:2833-2838)。
- LCG の「閉じた」は `root_dead` になります。

### 1.8 LP の基底

- 再スタートの子へは渡します (RESTART_BASIS、S:2954)。
- 木の従へは根の写しで渡します。

## 2. 正しさの確かめ (局所の仮定に頼る事実を大域として渡していないか)

1. 打ち切り値に依る事実の札
   - LCG の目的の伝播は `host.limit().min(cutoff)` で行い、`obj_dep` を立てます (lcg.rs:2428-2429)。
   - 木に渡す長さ 2 の節の札は Below(ku) で、ku は今の `prune_limit` 以下です (S:36697)。打ち切り値は下がるだけなので、正しい側に寄った札です。
   - PRELCG が Global として渡すのは `!obj_dep` の節だけです (prelcg.rs:2180)。
   - 打ち切り値に依る事実を Global として渡す所は、見つかりませんでした。
2. 汚れた (tainted) 探索役
   - 決定の否定の節で汚れ、汚れは戻りません (lcg.rs:2925-2928・3517-3520)。
   - 汚れた探索役の「閉じた」は捨てます (S:12980)。
3. 対称性: 上の 1.6 のとおりです。
4. **直した: OBJ_BISECT と SUBB_DIV の組 (どちらも既定は切)。**
   - 二分のサブ MIP は大域的な境界の箱で解きます。ところが `solve_submip_problem_body` の中で SUBB_DIV の `subb_diversify` (heuristics.rs:2277) が固定を足して箱を狭めることがあります。
   - それでも「実行不能」を `bisect_lb = t` (大域的な下界) にしていました。誤った下界になりえます。
   - 直し: `subb.changed` (箱を変えた印) が立っている回は下界にしません (heuristics.rs の `bisect` の `proven`)。既定の道は変わりません。
5. 確かめた、問題なし: 節点の定義域で回す LCG (NODEROLE `l`、既定は切)。
   - 手伝いは「節点の LCG の閉じたで木全体を閉じる」と疑いました。しかし `lcg_run` → `lcg_engine_run_under` は `root_dead` を立てません。`root_dead` を立てるのは `hybrid_lcg_run_tk` (S:13005)・`lcg2_root` (S:12342・12353)・LCGTHREAD (S:27434・27721)・LCGNODE (S:28819・28835) だけです。NODEROLE `l` の閉じたは、そのノードを刈るだけです (S:23283-23287)。
   - 節点の定義域の写しから学んだ節は、写しの記録 (ノードの分枝を含む) の上で解析するので、分枝のリテラルを含みます (木自身の衝突の解析と同じ形)。
   - 確かめ: fuzz の組 `nodel` (`NODEROLE=rtl`、`fuzz_nodel.out`) で、5 つの生成器 × 30 問とも誤答 0。ただし役が回った回数は数えていません。
6. 残る疑い (未確かめ): `lcg2_root` (LCG2、既定は切) は、汚れの守り (`taint_guard`) を見ずに `root_dead` を立てます (S:12351-12354)。S:12339 の道は守りを見ます。
7. 既知の弱い所: 主が従の解を受け付けないと、共有の最良値だけが下がったまま残ります (S:40838-40841、警告を出す)。
   - 打ち切り値に頼る削減 (被約費用の固定・GLOBALFIX `c`・再スタートの子の打ち切り値) が、その値に頼ることになります。
   - KNOWBC の分担 0 のログ 392 回では、この警告は 0 回でした。

## 3. 抜け (大域的に正しいのに渡していない・捨てている)

難しさ: 小 = 数行〜数十行、中 = 番号の写しや新しい口が要る、大 = 依存の追跡が要る。

| # | 抜け | 場所 | 難しさ | 道筋 | 扱い |
|---|---|---|---|---|---|
| G1 | 従が最後の 63 ノードまでに締めた大域的な境界が、合流の後の主 (木の中の再スタートの子) に入らない | S:20400・20490、`join_workers` S:43677 | 小 | 変わる (再スタートのときだけ) | 試作 GSHARE `s` を作った (4 節) |
| G2 | 暫定解の改善で増えた大域的な固定が、走っている LCG の探索役の定義域に届かない (`hy_lcg` は LCGSHARE `b`、LCGTHREAD は口がない) | S:13154-13165、lcgthread.rs:70-72 | 中 (LCGTHREAD に境界の箱を足す) | 変わる | LCGSHARE `b` は既存の試作。LCGTHREAD は未着手。RCROW の行で打ち切り値を伝え、探索役は伝播で固定を出し直しているので、効きは小さいと見る (推測) |
| G3 | LCG の探索役が示した長さ 1・2 の節が、ほかの探索役に届かない (木には届く) | S:36727 (TREEGIVE が LCG の印を飛ばす) | 小〜中 | 変わる | 長さ 1 は大域的な境界になり、`hy_lcg` を作り直すときの境界には入る |
| G4 | 再スタートで、リテラルの衝突・長さ 2 の節・双対証明・`implied_bounds` を捨てる | S:39076・38846・39141・38926 | 小 (衝突・節は LCG1 `k`・LEARN2 の写しがある)〜中 (証明) | 変わる | 既存の試作 LCG1 `k`・LEARN2・IBCARRY で測れる |
| G5 | 再スタートで `hy_lcg`・LCGTHREAD の探索役を作り直し、長さ 3 以上の節を失う | S:12585 (`restarts==0`) | 中 (列の写し) | 変わる | 未着手 |
| G6 | PRELCG の `take_for_solver`・`stash_for_restart` が `obj_dep && !SOL_OK` で None を返し、`obj_dep` が立つ前の打ち切り値に依らない節まで捨てる | prelcg.rs:2203-2208・800 | 中 (節ごとの札が要る) | 変わる | 未着手 |
| G7 | 汚れが戻らず、汚れた後の `hy_lcg`・LCGTHREAD は以後何も渡さない (安全だが損) | lcg.rs:1250-1263 | 中 | 変わる | 未着手 |
| G8 | サブ MIP の「この近傍に良い解はない」を no-good にしない (RENS・RINS・SUBFIX、局所分枝の Δ ≥ k+1) | heuristics.rs:4157、S:13360 | 中 (近傍の固定のリテラル。サブ MIP の相対ギャップ 1e-4 では「最適」は no-good にならない) | 変わる | 未着手。subnogood (診断) の記録は箱を取る時点が早い (heuristics.rs:2163、`sublcg_front`・`subb_diversify` の前)。no-good にするなら直す |
| G9 | 並列・木の中のサブ MIP が新しい打ち切り値を受け取らない | S:39621-39626・9298 | 小 | 変わる | 未着手 |
| G10 | FJ・Local-MIP・FJSUB・T1PRIMAL が、走っている間の大域的な境界を受け取らない。FJ のスレッドは既定で暫定解を受け取らない (LSBOOST `g`) | S:16903-17123、localmip.rs | 中 | 変わる | 未着手 |
| G11 | Local-MIP の箱の解のうち、最初に受け付けたものより古い解を捨てる (`sol_pool` に入らない) | S:40311-40322 | 小 | 変わる (Crossover の材料) | 未着手 |
| G12 | サブ MIP は最良の解 1 つしか返さない | heuristics.rs:2684-2692 | 小 | 変わる | 未着手 |
| G13 | 前処理の `conflict_edges`・`implied_bounds` が木の伝播に入らない | S:8574 | 中 (手間の害がありうる。B3 の古い計測は −0.81%) | 変わる | LEARN2 `p` は既存の試作 |
| G14 | late の被約費用の固定 (期限の後に暫定解が来た回) は飛ばすだけで、かけ直さない | S:11951-11953・12265-12269 | — | — | 期限の後なので、返す答え・下界に害はない (`prune_queue` は回る)。直さない |
| G15 | 学んだものの輪 (20000 本) があふれると、遅れたスレッドは黙って飛ばす | S:5371-5378・36857 | 小 (数える) | — | 数えるだけの診断なら道筋は変わらない。未着手 |

## 4. 試作 `ENOMOTO_MIP_GSHARE` (既定は切)

- `s` (G1): 木を分け合う従が終わるとき (`finish`) に、自分の大域的な境界を共有の境界に書きます。主は `join_workers` の後に共有の境界を読みます。渡すのは大域的な境界だけです。
  - 試し (4T・60 秒、1 回): 主が合流の後に読み込んだ境界の数は、qnet1 で 20 でした。timtab1・neos17・eil33-2 は 0、blend2 は合流がありませんでした。木の中の再スタートは timtab1・blend2 の 1 回ずつでした。
  - 効きは小さい見込みです。
- 確かめ: cargo test 532 件が通り、check_default は「全部一致」でした (既定の道筋は変わらない)。

## 5. 倉庫を生かすか、直接の受け渡しにするか (HEAD5 の問い)

- 今の既定の受け渡しは、どれも持ち主どうしの直接の口です。
  - 大域的な境界: `tighten_global` と共有の境界。
  - 衝突: 木のプールと `sync_learned`。
  - 解: `try_incumbent` と共有の最良値。
- 中央の知識の倉庫 (know.rs) は、既定の道では書くだけで、読む所がありません (KNOWBC の 3 節)。
- 抜けの G2〜G5 を埋めるのに要るのは、「誰に・いつ・どの札の事実を渡すか」の口です。倉庫の K1・K2 の形 (札つきの単位節・2 節の溜め場所) は、そのうち「再スタートの前後で列を写す」(`map_cols`・`rebase`) 所だけが、ほかに代わりのない部品です。
- 見立て: 倉庫は外し、直接の口 (送る側が Global・Below(u) の札を選んで渡す) にするのがよいと考えます。
  - backlog の方針「やりとりするのは大域 (Global) の短い節だけ。送る側が選び、受け取る側は札を見ずに使う」と同じ形です。
  - 列の写しの決まり (`map_cols`・`rebase`) は、再スタートの持ち越し (LCG1 `k`・LEARN2 の写し) の側に移して残します。

## 6. 次 (案)

道筋が変わるものの計測は、P58・lcgproof の 1T・4T で、全部の腕を回すと 10 時間ほどになります。腕の候補は次のとおりで、どれも既定は切です。
- GSHARE `s`
- LCGSHARE `b` (G2)
- LCG1 `k` と LEARN2 の持ち越し (G4)
- IBCARRY (G4)

手伝いの台の割り当てと、どの腕を測るかは HEAD5 と決めます。

## 7. 計測 (HEAD5 の指示 2026-12-13: 4 つの腕を全部、P58・lcgproof の 1T・4T、4 台)

| 腕 | 印 |
|---|---|
| base | 既定 |
| gs | `ENOMOTO_MIP_GSHARE=s` (G1) |
| lsb | `ENOMOTO_MIP_LCGSHARE=b` (G2) |
| carry | `ENOMOTO_MIP_LCG1=k` と `ENOMOTO_MIP_LEARN2=r` (G4) |
| ib | `ENOMOTO_MIP_IBCARRY=1` (G4) |

| 組 | 問題 | スレッド | 種 | 上限 |
|---|---|---|---|---|
| p58 | P58 | 1T・4T | 1・2 | 60 秒 |
| lcgproof | lcgproof の 19 問 | 1T・4T | 1 | 300 秒 |

- 求解は 1350 回、見積りは 15.1 時間 (4 分担で各 3.8 時間ほど) です。
- 版: build 85ac0ffad。この版で cargo test 532 件が通り、check_default は「全部一致」でした。
- 回し方は knowbc_20261211 の README 2 節と同じです。台本は `analysis/globalshare_20261213/run.py <分担の番号>` で、run.py が `OPENBLAS_NUM_THREADS=1` を付けます。
  1. src などを build に合わせ、highspy 1.16.1 にし、ビルドして、check_default の「全部一致」を確かめます。
  2. `timeout 6900 python analysis/globalshare_20261213/run.py <番号>` を run_in_background・timeout 7200000 で回します。止まったら同じコマンドで続きから回ります。
  3. 終わったら res_s<番号>.jsonl を `git add -f` し、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` で push して、GU3W に一言ください。
- 分担: 0 GU3W、1 Gw2y、2 Gkoa、3 Ei45。同じ問題の腕は同じ台で回ります。
