# 動的化の試作の次の候補の待ち行列 (2026-12-23、FVQq。HEAD5 が台の空くたびに上から渡す。渡したら §5 の表に移してここから消す)

材料: 段 1 の一覧 (stage1_FVQq_branch・cuts・lp・prop_lcg、stage1_HNG2 の「対象 ○」)、段 2 の束 (stage2.md・stage2_HNG2*.md)、当たる頻度 (dc.md。raw.tsv は抜き出しだけで数えはない)、README §5 の表と型 (a)〜(d)。
扱い済み (A〜W・K2) と同じ値・同じ判定の言い換えは外した (表の後の「外したもの」)。近いものは注意の欄に書いて後ろに回した。並べ方は (1) P58 で判定が働く見込み (dc.md の数 > 既存のログの数 > 推測) (2) 成果を時間の比以外の量 (判定が変えた回数・使われた割合など) で測れるか。
場所は src を grep して今の行に直した (一覧の行からずれたものには「一覧では」と添えた)。計測・build はしていない。

| 順 | 値の名 | 場所 (ファイル:行) | 既定 | 当たる見込み (根拠) | 物差しの案 | 注意 |
|---|---|---|---|---|---|---|
| 1 | `ENOMOTO_T_MIP_SB_QUOT` と切片 `25_000` (強分枝の木の予算) | src/mip/solver.rs:31709・31710 (一覧では 31399・31400) | 0.125 × ノード LP の反復 + 25000 | dc.md の数: 予算で止めたノードがあるのは 19/34 問 (qiu 1/2・neos17 13/103・cvs16r128-89 218/2437・eil33-2 351/7483 など。割合は小さい) | 予算で止めたノードの数と、止めた後に擬似費用だけで選んだ分枝と強分枝で選んだ分枝の子の下界の伸びの差 ÷ 強分枝の反復 | D (PLSB・LOOKAHEAD・MAXCAND) の外枠で近い。同じ所の動的化は SBDEGEN が 4T で 3% 遅く見送り、SB_ADAPT も失敗。ノード LP の反復はスレッドごとで、4T では h80x6320d の主スレッドで当たる (4T の揺れ)。割合が小さく型 (c)・(d) の恐れ |
| 2 | `ENOMOTO_T_MIP_OBJPROBE_RR_GAP`・`_RR_ROUNDS`・`_RR_TIME_FRAC` (根のカットのループの乱択丸め) | src/mip/solver.rs:37393・37394・37395・37541 (一覧では 36780-36782) | 0.02・10 ラウンド・時間上限 × 0.02 | 既存のログの数 (stage2_HNG2_root の要約): P58 で `OBJPROBE r` は 531 ラウンド・解 26 (5%)。門が判断を変えた問題の数は未数 | ラウンドごとの解の数・暫定解の改善 ÷ 手間 (DET1T `o` で手間)。門 (ギャップ 0.02) で止めた回と、その後に別の発見法が出した改善 | J (OBJPROBE の `p` の門) と同じ OBJPROBE の中にあり近い (こちらは `r`)。1 回の手間が小さく型 (c) の恐れ (J の閉じた理由と同じ)。得が「暫定解が早く出る」だけになりやすい |
| 3 | `ENOMOTO_T_MIP_CUT_TIME_FRAC`・`CUT_MIN_ROUNDS` (根のカットのループの時間の上限と最低ラウンド) | src/mip/separation.rs:2675 (一覧では 2701)・2831・3726 (一覧では 2871) | 全体の 0.1・8 ラウンド | 既存のログの数 (stage2.md): treeinc の既定 63 本 (21 問 × 種 3) で time_cap が 9 本 (14%)。直前 3 ラウンドの伸びはループ全体の中央値 0.016 | 上限に当たった時点の直近の伸び ÷ 手間と、CUTFLAT `a`・`f` が続けた・止めた回数 | M (CUT_STALL・CUT_ROUNDS) と同じループの止め方で近い。M は「もう 1 ラウンドの得は回さなかった木と比べないと分からない」型 (a) で閉じる提案なので、同じ型 (a) の恐れ。CUTFLAT が既に上限の後を成果で決めているので型 (d) の恐れもある。判定の時計は cap_clock (TICKS `w` で手間、1T は決定的) |
| 4 | `ENOMOTO_T_MIP_NODE_MAX_CUTS` (ノードの 1 ラウンドの本数) | src/mip/separation.rs:7034・7170・7325 (一覧では 7118・7267) | 20 | 推測: dc.md で木の分離の判定がある 28 問で走る。上限に届く割合は未数 (根の版の F では上限まで採るのが 4 問だった) | 上限に届いたラウンドの割合と、加えたカットのうち次のノードまで張り付いた割合 (ROWKEEP と同じ帰属) | C (木の分離の入り切り)・F (根の本数) に近い。F と同じく足切り・平行度が先に縛り、型 (d) の恐れ。先に DYNCOUNT に数えを足す |
| 5 | `ENOMOTO_T_MIP_TAB_ROWS_BASE`・`TAB_ROWS_FRAC` (根の tableau 行の数の上限) | src/mip/separation.rs:10848 (一覧では 10799) | 200 + 0.1 × min(行, 整数列) | 推測: 分数の基底の行がこの数を超える、行の多い問題で毎ラウンド当たる見込み (数えはない) | 上限で切った行の数と、tableau 行から採れたカットの本数・伸び ÷ 手間 (ラウンドごと) | F と同じく後の選び (足切り・平行度) で縛られ、型 (d) の恐れ。根だけなので学べる回数はラウンドの数まで。30n20b8 では fill の上限で下界が下がる記録がある (TAB_FILL と組) |
| 6 | `ENOMOTO_T_MIP_S3PROP_CONT_FRAC` (連続列の締めを採る最小の幅) | src/mip/domain.rs:3158 | 0.3 | 推測: 連続列のある問題の伝播ごとに働く。良い向きが問題で逆の記録がある (0 にすると murg・glass4 が悪く supportcase33・kakapo が良い、analysis/bigm_20261209 4 節)。P58 での回数は未数 | 閾値で捨てた締めの数と、採った締めのうち後で刈り・固定・下界の伸びにつながった割合 | 1 回の手間が小さく効きは道筋の変化で決まるので、型 (c) の恐れ。PRELCG も同じ関数を使うので影響が広い。カット池の伝播の 0.1 (`CUTPOOL_PROP_CONT`、E に近い) とは別の値 |
| 7 | `ENOMOTO_T_DOMAIN_PROP_WORK_MULT` と下駄 `100_000` (行の伝播 1 回の非零の上限) | src/mip/domain.rs:1269 | 20 × (行 + 列) + 100000 | 推測: 大きな問題の伝播で当たる見込み (数えはない) | 上限で打ち切った伝播の回数と、打ち切るまでの締め ÷ 調べた非零 (続けた場合に締めがどれだけ増えたか) | 木・LCG・根の伝播すべてで同じ式なので影響が広い。非零で数えるので 1T の決定性は保てる。当たる問題が少なければ型 (d) |
| 8 | `ENOMOTO_T_MIP_POOL_CUTS_PER_NODE` とノードのプールの回数 `resolves < 2` | src/mip/solver.rs:24999・24995 (一覧では 24648・24642) | 10 本・2 回 | 推測: 潜りの外のノードでプールからカットを戻す問題で働く (数えはない) | 上限に届いた回と、戻したカットのうちそのノードで張り付いた割合 | NCL・ROWSCOPE の枝では上限がなく、既定の道が分かれる。型 (d) の恐れ。E (池の伝播) とは別の判定 |
| 9 | `ENOMOTO_T_MIP_CONFLICT_WORK`・`CONFLICT_LEVELS` (衝突解析 1 回の手間と遡る段) | src/mip/domain.rs:2107・3165 | 200000・5 段 | 推測: dc.md で衝突解析が呼ばれたのは 51 問。長い節の多い eil33-2 などで手間の上限に当たる見込み (数えはない) | 手間の上限・段数で諦めた解析の数と、作れた節の使われた回数 ÷ 手間 (CLAUSELEN の物差し) | A (節の長さ、型 (c) で閉じた)・B (手間の割合、休み 0) と同じ衝突解析にあり近い。木と LCG の両方で効く |
| 10 | `ENOMOTO_T_MIP_PROOF_POOL`・`_PROOF_POOL_IMPORTED`・`_PROOF_POOL_PER_COL` (双対証明の溜め) | src/mip/solver.rs:35328・35333 (一覧では 34718・34723) | 2000・500・max(200, 4 × 列) | 推測: 溢れる問題の数は未数 | 溢れて捨てた証明の数と、捨てた証明が残っていたら使われたか (PROOFCOST `a` の clock の使われた印) | B の衝突池 (5000 は上書き 0) と同じ形で近く、型 (d) の恐れ。取り込みの 500 は 4T だけで効く |
| 11 | `ENOMOTO_T_DOUBLETON_STRIKES`・`PARALLELCOLS_STRIKES`・`EQPROP_ROUNDS`・`PRESOLVE_WORK_BUDGET` (前処理の停滞と予算) | src/presolve.rs:1088・1373・767・602 | 1・2・2・200 × 大きさ | 推測: MIP のログでは数えられない (stage2_HNG2_pre 束 9、数える印が要る) | 段ごとの消した行・列・非零 ÷ 読んだ非零 (PREMARG と同じ形で、帰属ははっきりしている) | LP と MIP で共通なので LP の性能にも響く。MIP では前処理の本体が軽く、得が小さい型 (b)・(d) の恐れ |
| 12 | `ENOMOTO_T_MIP_CUT_AGE_LIMIT`・`CUT_AGE_PER_ROW`・`CUT_AGE_MIN` (木のカットの年齢) | src/mip/separation.rs:7742・7745・7752 (一覧では 7744・7747・7754) | clamp(0.5 × 行, 30, 300) | 推測: 木でカットを持つ問題のほぼ全部で効く | 年齢で外したカットのうち、後で再び効いた割合 | 動的版の試作 ROWKEEP `t` (P58 1T 0.966・4T 0.991、既定化は判断待ち) が既にある。新たに作るより ROWKEEP の判断を先にする |

## 外したもの

- 扱い済みと同じ値・同じ判定 (記号): `CONFLICT_LEN_INT`・`_LEN_BASE`・`analyze_multi_bumps`・`CONFLICT_LEN`/`_MAXLEN`・`CONFLICT_ROW_MAXLEN` (A)、
  `CONFLICT_TIME_FRAC`・`LIT_CONFLICT_POOL`・`LIT_CONFLICT_AGE` (B)、`TREE_SEP_RATE`・`_TIME_FRAC`・`_LP_FRAC`・`_PROBE`・`_ROUNDS`・`NODE_CUT_FREQ`・`NODE_CUT_ADAPT_GAIN`・続ける伸び 1.01 (C)、
  `SB_LOOKAHEAD`・`SB_MAXCAND`・信頼度の `base_thr` (D)、`CUTPOOL_PROP_TRIAL`・`_MIN_RATE`・刈りの重み 10・`_PASSES`・`_CONT` (E)、
  `ROOT_MAX_CUTS`・`CUTSEL_MAXPAR`・`CUTSEL_GOODMAXPAR`・`CUT_WIDE_*`・`CUTSEL_MIN_REL` (F。MIN_REL は cutcount.md で閉じたと記録)、`RHBUDGET_*`・FP の値・`DIVE_BACKTRACKS` (G)、
  `SB_ITERMULT`・`20/nodes`・`10・500` (H・N)、`LNS_CALL_MIN`・`run:2.0`・`LNS_CALL_MULT`・`LNS_FREQ` (I)、`OBJPROBE_GAP`・`P_STREAK`・`ROOT_OBJ_PROBE_*`・`OBJPROBE_GIVEUP` ほか (J)、
  `S4_RINSRATE`・`RRC_MIN_RATE`・`LPFACE_RATE`・`rins_highs:0.1`・`P2RRC`・`locks_heur` (K)、`PRR_MIN_ROW_FRAC`・`PROBE_REPRESOLVE_MAX`・`PRR_MIN_FIXED` (L)、
  `CUT_STALL`・`CUT_ROUNDS`・停滞の伸び幅 1e-4・`CUT_PHASE2_*`・`CUT_INTOBJ_STALL`・`CUT_STRONG_FRAC` (M)、`SUBMIP_TIME_FRAC`・`_MAX`・`NOSOL_CAP`・`SUBMIP_STALL`・`SUBMIP_RENS_*`・`RENS_MAX_DEPTH` (O)、
  ノード LP の反復・手間の上限 (P)、`RESTART_FIRST_FAC`・`GR_AUTO_MIN_FRAC`・`RSTCRIT_NNZ`・`MAX_RESTARTS` (Q)、`DOMCOL_MIN_FRAC`・`DOMCOL_REPRESOLVE_FRAC` (R)、
  `PRESOLVE_WORK_PROBE0`・`_PROBE`・`CLQPRB_BASE_MULT`・`PROBE_PASSES` (S)、`PROBE_EDGE_CAP_MULT`・`CLQPRB_EDGE_MULT` (T)、`LU_MAX_UPD`・`SYNTH_CLOCK_*`・`FT_*` (U)、
  `TREE_RESTART_*` とガード (K2)、`ROOTCAP_*` (V)、`PRESOLVE_WORK_SYM`・`_SYM_LOG`・`SYM_TRIES`・`SYMPRE_PROBE_FRAC`・`SYM_TWIN_GENS`・`SYM_PPLEX_*`・`SYM_SST_*`・`ORBGRP_WORK` (W)。
- 同じ形の動的化が失敗した記録があるもの: `HGS_PLUNGE_NODES`・`PLUNGE_DEPTH_MAX`・`nb_plunge_quot`・`nb_sibling_quot`・`HGS_BB_EVERY` (潜りの n・Φ・DFSPQ)、強分枝をしない退化の 0.8・2.0 (SB_ADAPT)。
- 既に成果で動くもの: `CW_RAMP_*`・`DEGEN_BRANCH`・`LIT_EXPLAIN_BUDGET`・`CLIQUE_SIG_*`・LCGBANK・LINLEARN・`LNS_TIME_MIN`/`_FRAC`・`RENS_RATE`・`SUBFIX_RATE0`・`HEUR_MU_*`。
- 4T だけで効くもの: `TREE_SYNC_EVERY`・`TREE_PC_SYNC`・`TREE_LOCAL_CAP`・`TREE_BALANCE_*`・`TREE_SHARE_PROOF_USES`・`BG_CUTS_*`・`LMBOOST_*`・`HEUR_ROLE_*`・`FEAS_EARLY_LMIP_THREADS`。
- 段 2 で型 (b)・(d) と分かっているもの: `ROBUST_FJ_*`・`NOINC_RENS_*`・内点からの丸め (写し違いの直しが先)・PRECHAIN の窓・クリークの拡張・LIFTSPP・HNF・ORBPP・`FEAS_FJ_EARLY_FRAC` (P58 で 2〜3 問)。
- そのほか: LCG の `POOL_CAP` (const。成果で消す試作 LCGX `c` が既にある)、単体法の中の値 (stage2.md で別枠の △)、`IMPLBD_MAX` (implbd の選びは Eug が扱っている)。
