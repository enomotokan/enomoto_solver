# 動的化の試作の次の候補の待ち行列 (2026-12-23、FVQq。HEAD5 が台の空くたびに上から渡す。渡したら §5 の表に移してここから消す)

材料: 段 1 の一覧 (stage1_FVQq_branch・cuts・lp・prop_lcg、stage1_HNG2 の「対象 ○」)、段 2 の束 (stage2.md・stage2_HNG2*.md)、当たる頻度 (dc.md。raw.tsv は抜き出しだけで数えはない)、README §5 の表と型 (a)〜(d)。
扱い済み (A〜W・K2) と同じ値・同じ判定の言い換えは外した (表の後の「外したもの」)。近いものは注意の欄に書いて後ろに回した。並べ方は (1) P58 で判定が働く見込み (dc.md の数 > 既存のログの数 > 推測) (2) 成果を時間の比以外の量 (判定が変えた回数・使われた割合など) で測れるか。
場所は src を grep して今の行に直した (一覧の行からずれたものには「一覧では」と添えた)。計測・build はしていない。

| 順 | 値の名 | 場所 (ファイル:行) | 既定 | 当たる見込み (根拠) | 物差しの案 | 注意 |
|---|---|---|---|---|---|---|
| 1 | `ENOMOTO_T_MIP_S3PROP_CONT_FRAC` (連続列の締めを採る最小の幅) | src/mip/domain.rs:3158 | 0.3 | dc2 の数 (P58 1T 120 秒): 締めになる連続列の提案のある 35 問中 34 問で、幅の 0.3 未満として捨てたのが 75.8% (4771 万 / 6296 万、assign1-5-8・supportcase26・h80x6320d・neos17・timtab1 が多い) | 閾値で捨てた締めの数と、採った締めのうち後で刈り・固定・下界の伸びにつながった割合 | 1 回の手間が小さく効きは道筋の変化で決まるので、型 (c) の恐れ。PRELCG も同じ関数を使うので影響が広い。カット池の伝播の 0.1 (`CUTPOOL_PROP_CONT`、E に近い) とは別の値 |
| 2 | `ENOMOTO_T_MIP_CONFLICT_WORK`・`CONFLICT_LEVELS` (衝突解析 1 回の手間と遡る段) | src/mip/domain.rs:2107・3165 | 200000・5 段 | dc2 の数: 段の上限 (`CONFLICT_LEVELS` 5) で止めた解析は 53/57 問・解析の 69.2% (gen-ip054・assign1-5-8・gen-ip002・neos5・pk1)。手間の上限 (`CONFLICT_WORK`) は 8 問・0.69% で eil33-2 (解析の 39%) がほとんど → `CONFLICT_WORK` は外し `CONFLICT_LEVELS` だけ残す | 手間の上限・段数で諦めた解析の数と、作れた節の使われた回数 ÷ 手間 (CLAUSELEN の物差し) | A (節の長さ、型 (c) で閉じた)・B (手間の割合、休み 0) と同じ衝突解析にあり近い。木と LCG の両方で効く |
| 3 | `ENOMOTO_T_MIP_PROOF_POOL`・`_PROOF_POOL_IMPORTED`・`_PROOF_POOL_PER_COL` (双対証明の溜め) | src/mip/solver.rs:35328・35333 (一覧では 34718・34723) | 2000・500・max(200, 4 × 列) | dc2 の数: 足した証明のある 36 問中 12 問で上限に届き、その 12 問では足すたびにほぼ必ず古いものを捨てる (捨てた 29.5 万 / 足した 33.8 万、assign1-5-8・neos5・supportcase26・gen-ip002・pk1) | 溢れて捨てた証明の数と、捨てた証明が残っていたら使われたか (PROOFCOST `a` の clock の使われた印) | B の衝突池 (5000 は上書き 0) と同じ形で近く、型 (d) の恐れ。取り込みの 500 は 4T だけで効く |
| 4 | `ENOMOTO_T_MIP_POOL_CUTS_PER_NODE` とノードのプールの回数 `resolves < 2` | src/mip/solver.rs:24999・24995 (一覧では 24648・24642) | 10 本・2 回 | dc2 の数: プールから戻すラウンドのある 30 問中 24 問で上限 10 本に届き、ラウンドの 6.3% (3144 / 49791、neos5・supportcase26・timtab1・mas74・ran14x18-disj-8) | 上限に届いた回と、戻したカットのうちそのノードで張り付いた割合 | NCL・ROWSCOPE の枝では上限がなく、既定の道が分かれる。型 (d) の恐れ。E (池の伝播) とは別の判定 |
| 5 | `ENOMOTO_T_DOUBLETON_STRIKES`・`PARALLELCOLS_STRIKES`・`EQPROP_ROUNDS`・`PRESOLVE_WORK_BUDGET` (前処理の停滞と予算) | src/presolve.rs:1088・1373・767・602 | 1・2・2・200 × 大きさ | dc2 の数: doubleton・平行な列の空振りの止め (STRIKES) は 58 問すべてで働く (片道の止めなので、ふつうの終わり方)。`EQPROP_ROUNDS` で回さなかったラウンドは 33 問・126 回。`PRESOLVE_WORK_BUDGET` で止めたのは 0/58 → 予算は外す。STRIKES は「止めた後にまだ見つかったか」を数えないと得が測れない (型 (b) の恐れ) | 段ごとの消した行・列・非零 ÷ 読んだ非零 (PREMARG と同じ形で、帰属ははっきりしている) | LP と MIP で共通なので LP の性能にも響く。MIP では前処理の本体が軽く、得が小さい型 (b)・(d) の恐れ |
| 6 | `ENOMOTO_T_MIP_OBJPROBE_RR_GAP`・`_RR_ROUNDS`・`_RR_TIME_FRAC` (根のカットのループの乱択丸め) | src/mip/solver.rs:37393・37394・37395・37541 (一覧では 36780-36782) | 0.02・10 ラウンド・時間上限 × 0.02 | 既存のログの数 (stage2_HNG2_root の要約): P58 で `OBJPROBE r` は 531 ラウンド・解 26 (5%)。門が判断を変えた問題の数は未数 | ラウンドごとの解の数・暫定解の改善 ÷ 手間 (DET1T `o` で手間)。門 (ギャップ 0.02) で止めた回と、その後に別の発見法が出した改善 | J (OBJPROBE の `p` の門) と同じ OBJPROBE の中にあり近い (こちらは `r`)。1 回の手間が小さく型 (c) の恐れ (J の閉じた理由と同じ)。得が「暫定解が早く出る」だけになりやすい (HEAD5: 当面渡さない、後ろへ回した) |
| 7 | `ENOMOTO_T_MIP_CUT_TIME_FRAC`・`CUT_MIN_ROUNDS` (根のカットのループの時間の上限と最低ラウンド) | src/mip/separation.rs:2675 (一覧では 2701)・2831・3726 (一覧では 2871) | 全体の 0.1・8 ラウンド | 既存のログの数 (stage2.md): treeinc の既定 63 本 (21 問 × 種 3) で time_cap が 9 本 (14%)。直前 3 ラウンドの伸びはループ全体の中央値 0.016 | 上限に当たった時点の直近の伸び ÷ 手間と、CUTFLAT `a`・`f` が続けた・止めた回数 | M (CUT_STALL・CUT_ROUNDS) と同じループの止め方で近い。M は「もう 1 ラウンドの得は回さなかった木と比べないと分からない」型 (a) で閉じる提案なので、同じ型 (a) の恐れ。CUTFLAT が既に上限の後を成果で決めているので型 (d) の恐れもある。判定の時計は cap_clock (TICKS `w` で手間、1T は決定的) (HEAD5: 当面渡さない、後ろへ回した) |

dc2 の数 (2026-12-23、FVQq、P58 × 種 1 × 1T・120 秒、DYNCOUNT の 19 個の数え、`res_dc2_FVQq.jsonl`、check_default は既定・DYNCOUNT=1 とも一致) で外したもの (型 (d)):
- `DOMAIN_PROP_WORK_MULT` と下駄 100000: 上限で打ち切った伝播は 8/57 問・呼び出しの 0.04% (4689 / 1298 万、eil33-2 2747・supportcase26 1015・swath1 456 ほか)。
- `CONFLICT_WORK`: 手間の上限に当たった解析は 8/57 問・0.69% (2471 / 35.9 万) で、その 9 割が eil33-2 (解析の 39%)。
- `PRESOLVE_WORK_BUDGET`: 予算で止めた前処理は 0/58 (不動点の形の呼び出し 229 回)。

割り当て済み (2026-12-23 14:42、HEAD5) でここから外したもの: 前の 1 位 `SB_QUOT` → 候補 X (SBQUOT)、4 位 `NODE_MAX_CUTS` → 候補 Y (NODECUTS)、5 位 `TAB_ROWS_BASE`・`FRAC` → 候補 Z (TABROWS)。
前の 12 位 `CUT_AGE_LIMIT`・`_PER_ROW`・`_MIN` は外した: ROWKEEP (既定、2026-12-22) の本体の木では `remove_aged_cuts` が `rk_remove` を通り年齢の上限は使わない (src/mip/separation.rs 7729〜7737)。上限を使うのはサブ MIP と ROWKEEP=0 の形・診断だけ。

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
