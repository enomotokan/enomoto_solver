# 動的化の試作の次の候補の待ち行列 (2026-12-23、FVQq。HEAD5 が台の空くたびに上から渡す。渡したら §5 の表に移してここから消す)

材料: 段 1 の一覧 (stage1_FVQq_branch・cuts・lp・prop_lcg、stage1_HNG2 の「対象 ○」)、段 2 の束 (stage2.md・stage2_HNG2*.md)、当たる頻度 (dc.md。raw.tsv は抜き出しだけで数えはない)、README §5 の表と型 (a)〜(d)。
扱い済み (A〜W・K2) と同じ値・同じ判定の言い換えは外した (表の後の「外したもの」)。近いものは注意の欄に書いて後ろに回した。並べ方は (1) P58 で判定が働く見込み (dc.md の数 > 既存のログの数 > 推測) (2) 成果を時間の比以外の量 (判定が変えた回数・使われた割合など) で測れるか。
場所は src を grep して今の行に直した (一覧の行からずれたものには「一覧では」と添えた)。計測・build はしていない。

**測定の決まり**: README.md §4 の「既定化の候補の決まり」1〜5。とくに 5 (2026-12-24): P58 の比は 58 問の値 (主) に「10teams を除いた値」(参考) を必ず併記する。1T の既定の 10teams の約 4 秒は当たりの道筋で、LP の道筋を揺らすと中央値 17 秒・最大 300 秒になり、多くの試作の比を濁らせるため (../tenteams_20261224/README.md)。

決まり: P58 の数えで「一度も効かない」値でも、外す前に P58 の外の難しい問題で道筋を比べる。実例: `SUBFIX_LOW` 0.1 は P58 の 48 問では外しても道筋が同じだったが、supportcase33 では根の RENS のサブ MIP を止めていて、外すと道筋が変わったので戻した (2026-12-24、analysis/removeA_20261224)。

| 順 | 値の名 | 場所 (ファイル:行) | 既定 | 当たる見込み (根拠) | 物差しの案 | 注意 |
|---|---|---|---|---|---|---|
| 1 | `U_HYPER_ABORT_FRACTION` 0.25・`FTRAN_U_HYPER_DENSITY` 0.1・`_TAU_DENSITY` 0.1 (LP の超疎の U 段) | src/simplex/ (sweep_lp.md 3 節) | 0.25・0.1・0.1 | SWEEP-LP の数え (P58 種 1・1T 120 秒): 超疎の U 段 270 万・密度の判定 1416 万 × 2、half で判定の 10.7% / 9.0%・dbl で 17.2% / 14.8% が変わる (52〜54 問) | 道筋が同じまま (コードの注記でビット一致) なので、LP の秒・FTRAN の秒だけで比べられる | 秒の得は未測定。4T の揺れを受けない (道筋が同じ) → **閉じた** (SWEEP-LP、型 (c)、sweep_lp.md 7 節、4bb6b728b): 12 問の命令数で、問題ごとに半分・既定・2 倍の最良を選べても LP の得は 0.34% |
| 2 | `BTRAN_HYPER_FRACTION` 0.1・`BTRAN_L_SCATTER_FRACTION` 0.1 | src/simplex/ (sweep_lp.md 3 節) | 0.1・0.1 | 同: 777 万・2062 万の判定、half 10.9% / 5.8%・dbl 26.2% / 9.1% (33〜51 問)、2 倍側の境に多い | `BTRAN_HYPER` は道筋が同じ (注記でビット一致)、`L_SCATTER` は未確認。BTRAN の秒で比べる | 秒の得は未測定 → **閉じた** (同): 最良を選べても LP の得は 0.19%、`BTRAN_L_SCATTER_FRACTION` は見積りの上限で約 0.8%。どちらも値を変えると道筋が変わる (前者は手間の数え方、後者は足す順。「道筋が同じ」は誤りで sweep_lp.md 3 節を直した) |
| 3 | `PRICE_LIST_DENSITY` 0.1・`PRICE_DENSE_RESULT_RATIO` 1.0・`XB_LIST_DENSITY` 0.3 | src/simplex/ (sweep_lp.md 3 節) | 0.1・1.0・0.3 | 同: 1285 万・444 万・1416 万の判定、half 6.2% / 10.6% / 2.0%・dbl 14.7% / 6.2% / 8.0% (14〜52 問) | 道筋が同じ (注記でビット一致)。反復ごとの行・列の走査の秒で比べる | 秒の得は未測定 → **閉じた** (同): 最良を選べても LP の得は 0.23% |
| 4 | `ENOMOTO_T_EXT_CUTOFF_EVERY` 8 (LP の打ち切りの検査の間隔) | src/simplex/ (sweep_lp.md 3 節) | 8 | 同: 検査 241 万・止めた 17.6 万、検査の手間が LP の 1% を超える問題 40、全体で LP の 3.4% (nw04 13%・neos-1456979 8%) | 止める反復がずれるので道筋が変わる。検査の手間と遅れた反復の数で測る | 型 (c) の恐れ (HEAD5、2026-12-23 22:35: 予測の形を SYMCAP に渡した) |
| 5 | `PIVOT_SEARCH_LIMIT` 64 (HiGHS は 8) | src/simplex/ (sweep_lp.md 3 節) | 64 | 同: 軸の選び 2195 万、32 列なら別の軸 15.0%・64 で止めた回 22.1% (29 問) | 軸が変わると丸めが変わり道筋が変わる。分解の秒と分解後の非零で測る | 通常の分解は全体の 0.75% で得の上限が小さい (型 (b) の恐れ) (HEAD5、同: TABROWS に渡した) → TABROWS が型 (c) で閉じる提案 (HEAD5 の判断待ち、pivlimit.md): 10 問 × 種 1〜3 × 1T 300 秒、同じ道筋を 1 として 16/def 0.911 [0.807, 0.999]・8/def 1.208 [0.932, 1.769]。16 の得は軸の上限と無関係な mzzv42z の既定の空回り (DUAL_RANGE_CHECK の反転) で、除くと 0.960 [0.902, 1.016]・1.267。反復あたりの LP の秒は 16 で 1.001・8 で 1.029、天井が LP の 1% を越えるのは 30n20b8 だけ |
| 6 | `RRC_RATE` 0.5 (pre+root+heur) | sweep_pre.md 6 節 | 0.5 | SWEEP-PRE の数え (P58 種 1・1T): 30/43 回 (25 問) が上限で止まる | 固定率の記録から決める案。止めた後の固定の数で測る | 成果は未測定 → **閉じた** (SWEEP-PRE、sweep_pre2.md、3dd1ae919): 0.3 は 1.018 [0.974, 1.063]・0.7 は 1.012 [0.974, 1.051]、既定のまま |
| 7 | `FIXPOINT_RELTOL` 1e-3 | sweep_pre.md 6 節 | 1e-3 | 同: 1e-9 にそろえて変わる判定は 5/3548 回 | 値をなくす (1e-9 にそろえる) 簡素化の案 | 型 (d) に近い。簡素化として扱う → **HEAD5 の採否待ち** (sweep_pre2.md): `FIXPOINT_RELTOL=1e-9`・`TREERR=os`・`SCIPGATE=os` の束 (値が 4 つ減る) で P58 種 1・2 の時間比は 1T 0.978 [0.953, 1.003]・4T 0.981 [0.933, 1.032]。心配は ns1116954 種 2 の 1T (束は 4 回中 2 回時間切れ、既定は 0 回)。既定は変えていない。種 3・4 を足した束 (`SHIFTPROP_BACKTRACKS` を含む 4 つ) は 1T 0.990 [0.968, 1.012]・4T 0.986 [0.956, 1.016] (版 9c9808327、sweep_pre2.md 1 節)。既定にするかは HEAD5 が利用者に伺う |
| 8 | `SHIFTPROP_BACKTRACKS` 20 | sweep_pre.md 6 節 | 20 | 同: サブ MIP の 56% (17 問) が上限であきらめる | 伝播の手間の上限だけにする案 | サブ MIP の中の値 → **閉じた** (SWEEP-PRE、sweep_pre2.md): 10・40・手間の上限だけで 0.997・0.997・1.001、既定のまま |
| 9 | 木のランダム丸めの予算 /20 + 10000 | sweep_pre.md 6 節 | /20 + 10000 | 同: 外側の成功は 7/14785 回 | 外側の木では回さず、サブ MIP では予算なしにする案 | 型 (b) に近い (外側の得がほぼ 0) → `TREERR=os` として 7 の束に入れた (HEAD5 の採否待ち、sweep_pre2.md) |
| 10 | `scip_heur_ok` 0.01 | sweep_pre.md 6 節 | 0.01 | 同 | 暫定解がないときだけ回す案 | 成果は未測定 → `SCIPGATE=os` として 7 の束に入れた (HEAD5 の採否待ち、sweep_pre2.md) |
| 11 | `PATH_AGG_MAX_LEN` 6 (cuts) | sweep_cuts.md 3 節 | 6 | SWEEP-CUTS の数え (P58 種 1・1T 120 秒、版 50d897195) | 半分・2 倍で判断が変わる回 ÷ 判定 (3 節) | 成果は未測定 → **閉じた** (型 (c)、既定のまま、ceil_cuts.md、SWEEP-CUTS): 1T 300 秒 15 問 × 種 1〜3 で 3 は 1.152 [0.956, 1.481]・12 は 1.134 [1.041, 1.235]、問題ごとに選ぶ天井 (一つ抜き) 1.036 [0.967, 1.121] |
| 12 | `NODE_CUT_MAXLEN_MIN` 50 | sweep_cuts.md 3 節 | 50 | 同 | 同 | 成果は未測定 → **閉じた** (型 (c)、既定のまま、ceil_cuts.md): 25 は 0.998 [0.880, 1.175]・100 は 1.009 [0.955, 1.065]、天井 0.964 [0.896, 1.026] |
| 13 | `D2B_AGE` 5 | sweep_cuts.md 3 節 | 5 | 同 | ROWKEEP の物差しに含めるだけで済むかもしれない | 成果は未測定 (担当 JCST) |
| 14 | `CUTSEL_HIGHS_MAXPAR` 0.5 | sweep_cuts.md 3 節 | 0.5 | 同 | 同 | 型 (c) の恐れ (F の CUTSEL_MAXPAR と同じ形) → CONFLEVELS が型 (c) で閉じる案 (HEAD5 の判断待ち、highsmaxpar.md): 1T 300 秒 16 問 × 種 1〜3 (mc11・timtab1 を除く) で 0.25/0.5 0.996 [0.932, 1.050] (種ごと 0.970・0.998・1.020)、1.0/0.5 1.029 [0.993, 1.065] (1.046・1.038・1.003)。4T なし、試作なし |
| 15 | MPSEP の `P0` 8・`NV` 1 | sweep_cuts.md 3 節 | 8・1 | 同 (通るのは 11 問だけ) | 同 | 当たる問題が少ない (担当なし、2026-12-23 23:48) |
| 16 | `DEGEN_BRANCH=l` の真ん中 0.8 (branch+prop) | sweep_branch.md | 0.8 | SWEEP-BRANCH の数え (P58 1T 120 秒・種 1、32 問 4T 120 秒) | 鍵 `b_<名>_j`/`_h`/`_d` | 既に成果で動く仕組みの中の定数 (前に「成果で動く」として外したが、真ん中の値は判断を変えていた) (Ei45 が天井を計測中: 判断がよく変わる 15 問 × 種 1〜3 × 1T 300 秒、analysis/brceil_20261223/) → **閉じた** (同): 0.7 は 0.968 [0.930, 1.000]・0.9 は 0.996 [0.935, 1.077]、ほかの種で選んだ比 1.008。既定でない 4 腕がどれも 1 未満なのは共用した既定の腕が遅めに出たため |
| 17 | 次ノードの見積もり `est_of` の重み 0.5 | sweep_branch.md | 0.5 | 同 | 同 | 成果は未測定 → **閉じた** (SWEEP-BRANCH、揺れ、sweep_branch_ceil.md、af4829d4ea): 15 問 × 種 3 × 1T 300 秒で 0.25 は 0.971 [0.912, 1.029]・1.0 は 0.971 [0.884, 1.050]、両向きで同じくらい速く、3 種そろって同じ腕が良い問題 0/15 |
| 18 | `HY_DYNW_MULT` 1 | sweep_branch.md | 1 | 同 | 同 | 成果は未測定 (Ei45 が天井を計測中: 判断がよく変わる 15 問 × 種 1〜3 × 1T 300 秒、analysis/brceil_20261223/) → **閉じた** (Ei45、揺れ、analysis/brceil_20261223/README.md、d6d32be1e6): 18 問 × 種 1〜3 × 1T 300 秒で 0.5 は 0.982 [0.932, 1.027]・2 は 0.966 [0.916, 1.027]、3 種そろって同じ腕が良い問題 0、ほかの種で選んだ比 0.978 |
| 19 | `CW_RAMP_MID` 0.69 (σ ≥ 0.5 の切り替え `b_ramphcs_*` は既定で `CONFLICT_WEIGHT_RAMP_HCS` が入り判断を変えないので外した、SWEEP-BRANCH の訂正) | sweep_branch.md | 0.69 | 同 | 同 | 既に成果で動く仕組みの中の定数 → **閉じた** (Eug、型 (c)、analysis/nodesep_20261222/res_cwmid.jsonl、c0330f2d4a): 15 問 × 種 3 × 1T 300 秒で 0.345 は 0.962 [0.901, 1.019] (種ごと 0.920・0.981・0.986)、1.38 は 0.967 [0.921, 1.014] (0.915・0.954・1.036)。半分・2 倍の両向きで速くなるのは揺れ、最良の値が種の間でそろうのは neos17 だけ |
| 20 | LCG の活動度の減衰 0.95 | sweep_branch.md | 0.95 | 同 | 同 | 成果は未測定 → **閉じた** (同): 0.975 は 0.979 [0.924, 1.023]・0.90 は 0.971 [0.931, 1.010]、3 種そろう問題 0/15 |
| 21 | `ENOMOTO_T_MIP_OBJPROBE_RR_GAP`・`_RR_ROUNDS`・`_RR_TIME_FRAC` (根のカットのループの乱択丸め) | src/mip/solver.rs:37393・37394・37395・37541 (一覧では 36780-36782) | 0.02・10 ラウンド・時間上限 × 0.02 | 既存のログの数 (stage2_HNG2_root の要約): P58 で `OBJPROBE r` は 531 ラウンド・解 26 (5%)。門が判断を変えた問題の数は未数 | ラウンドごとの解の数・暫定解の改善 ÷ 手間 (DET1T `o` で手間)。門 (ギャップ 0.02) で止めた回と、その後に別の発見法が出した改善 | J (OBJPROBE の `p` の門) と同じ OBJPROBE の中にあり近い (こちらは `r`)。1 回の手間が小さく型 (c) の恐れ (J の閉じた理由と同じ)。得が「暫定解が早く出る」だけになりやすい (HEAD5: 当面渡さない、後ろへ回した) |
| 22 | `ENOMOTO_T_MIP_CUT_TIME_FRAC`・`CUT_MIN_ROUNDS` (根のカットのループの時間の上限と最低ラウンド) | src/mip/separation.rs:2675 (一覧では 2701)・2831・3726 (一覧では 2871) | 全体の 0.1・8 ラウンド | 既存のログの数 (stage2.md): treeinc の既定 63 本 (21 問 × 種 3) で time_cap が 9 本 (14%)。直前 3 ラウンドの伸びはループ全体の中央値 0.016 | 上限に当たった時点の直近の伸び ÷ 手間と、CUTFLAT `a`・`f` が続けた・止めた回数 | M (CUT_STALL・CUT_ROUNDS) と同じループの止め方で近い。M は「もう 1 ラウンドの得は回さなかった木と比べないと分からない」型 (a) で閉じる提案なので、同じ型 (a) の恐れ。CUTFLAT が既に上限の後を成果で決めているので型 (d) の恐れもある。判定の時計は cap_clock (TICKS `w` で手間、1T は決定的) (HEAD5: 当面渡さない、後ろへ回した) |

dc2 の数 (2026-12-23、FVQq、P58 × 種 1 × 1T・120 秒、DYNCOUNT の 19 個の数え、`res_dc2_FVQq.jsonl`、check_default は既定・DYNCOUNT=1 とも一致) で外したもの (型 (d)):
- `DOMAIN_PROP_WORK_MULT` と下駄 100000: 上限で打ち切った伝播は 8/57 問・呼び出しの 0.04% (4689 / 1298 万、eil33-2 2747・supportcase26 1015・swath1 456 ほか)。
- (訂正、CONFLEVELS) dc2 の `POOLNODE_CAP` の「上限に届いた 6.3%」は数え落とし (LP の行数の増えで判定していて、先に古い行を外すと増え方が足りない)。直接の数えでは 23/30 問・ラウンドの 35%。
- `CONFLICT_WORK`: 手間の上限に当たった解析は 8/57 問・0.69% (2471 / 35.9 万) で、その 9 割が eil33-2 (解析の 39%)。
- `PRESOLVE_WORK_BUDGET`: 予算で止めた前処理は 0/58 (不動点の形の呼び出し 229 回)。

dc2 の「`CONFLICT_LEVELS` で止めた解析 69.2%」は、5 段目以降で節の出ない段に来た割合で、捨てた節の割合ではない (CONFLEVELS の訂正、conflevels.md)。
前処理の止め (`DOUBLETON_STRIKES`・`PARALLELCOLS_STRIKES`・`EQPROP_ROUNDS`) は外した (型 (d)、2026-12-23、FVQq、`jobs_prelatch.json` → `res_prelatch_FVQq.jsonl`):
止めを外した腕 (3 つとも 1e6) と既定を P58 × 種 1 × 1T・120 秒で比べ、MIP の前処理 (サブ MIP を除く、かけ直しを含む) の削減を DYNCOUNT の `pre_mip_*` で数えた。
消した行・列・非零が変わったのは 2/58 問だけ (mc11 行 11 → 9・非零 49 → 54、graph20-20-1rand 行 15947 → 15207 と外した方が少ない)。doubleton・平行な列を回した回は mc11 で 5 → 16・6 → 16 に増えたが削減は増えない。
前処理の秒の和は 2.24 → 2.23 秒、解く時間の比 (秒 + 10 の相乗平均) は 1.000。止めは空振りの後に見つかる物がない所で止めている。

SWEEP-LP (2026-12-23、701564275、sweep_lp.md) のふるいから 1〜5 を足した。道筋が同じまま測れる 1〜3 は、型 (c) の揺れを受けず秒だけで決められる。数えていないもの: `DENSE_ETA_FRACTION`・`TAU_GP_FRACTION`・`DENSE_RHS_FRACTION`、`BORDER_*` の半分・2 倍。強分枝の子の反復の上限 clamp(10, 500) の 500 は全体の 0.1〜0.4% でしか効かないが cvs16r128-89・30n20b8・graph20-20-1rand に集中 (sweep_lp.md 4.4 節、SWEEP-BRANCH へ)。

SWEEP-PRE (2026-12-23、fec7bd46a、sweep_pre.md) のふるいから 6〜10 を足した (どれも数えだけ、1T・種 1、成果は未測定)。次点: `PROBE_PASS_FRAC` 0.01・`GAP1_PROBE_ITERMULT` 2.0・`DENSE_DENSITY` 0.03。
一度も効かずなくせる見込み: `LIFTSPP_GROW`・`PROBE_PASSES`・`PRESOLVE_WORK_PROBE_SUB`・`PARALLEL_KEPT_TRIES`・`SUBFIX_LOW`・`SUBFIX_TRIES`。既定で通らない: `ENUM_ADAPT_ROWS`/`MID`・`FIXPOINT_RELTOL_PRR`・`FJ_POOR_GAP`・`WC_LOCKFILL`・`WC_CAPFIX`。
pre+root+heur で数えていないもの: 4T だけの 17 個、run:2.0、hnf_presolve:3、手の選び方の値 (`LOCALMIP_SAMPLE_*`・SP・`CHAIN_DEPTH` など)。
続き (2026-12-24、SWEEP-PRE、sweep_pre2.md、3dd1ae919): 6・8 を閉じた。表にない `DOMCOL` の組の上限と `OUTCOME_MIN_NODES` も閉じた (既定のまま)。7・9・10 は束 (`FIXPOINT_RELTOL=1e-9`・`TREERR=os`・`SCIPGATE=os`) にして HEAD5 の採否待ち。snap/restore の誤りの影響はない。

SWEEP-CUTS (2026-12-23、版 50d897195、sweep_cuts.md) のふるいから 11〜15 を足した (既定で通る 53 個を P58 1T 120 秒・種 1、4T だけの値は 4T 60 秒で数えた。試作・腕の比べなし)。次点: `CLIQUE_EXTEND_MIN_FRAC`・`MCF_CLUSTERS`。`STALL_NFRAC` 0.9 は候補 M の判定の中の値、`POOL_ROUNDS` 2 は候補 AD へ。
unhandled.tsv の直し (SWEEP-CUTS): 既定で通らない `CUTSEL_FC_MIN_REL`/`MAXPAR`・zerohalf の `MIN_VIOL`・`CUT_AGE_*`・`HCM_AGE_LIMIT`・`BG_CUTS_STALL`・`BG_CUTS_WAIT_WIN`/`EPS`。行き先が決まっている `CUT_PHASE2_*`・`CUT_WIDE_*`・`CLIQUE_SIG_*`・`TREE_SEP_PROBE`/`LP_FRAC`/`ROUNDS`・続ける伸び 1.01。
共通の形 (SWEEP-CUTS、698063859): `sweep_cuts/keys_1t.jsonl`・`keys_4t.jsonl` は問題ごとに 1 行、鍵 `c_<値>_<root|node>_j`/`_h`/`_d` (判定した回・半分で変わる回・2 倍で変わる回)。分枝の領域の `b_<名>_j`/`_h`/`_d` と同じ並び。影で数えた値の `_h`/`_d` は「変わりうる回 × 影で実際に変わった割合」の見積もりで小数、変わりうる回そのものは `_mh`/`_md`。判定しなかった問題には鍵がない (0 とみなす)。ソルバーの DYNCOUNT の行でなく、ログから変換したもの。
読み (SWEEP-CUTS、ceil_cuts.md): 採るカットが木の 52% のラウンドで変わる値でも秒の得は出なかった。「半分・2 倍で変わる割合」の大きさは得の見込みの順には使えない (当たらない値を外す篩としてだけ使う)。
注意 (SWEEP-CUTS): 診断の `ticks::snap`/`restore` は DIAG (TICKFILL の d で手間の合計に入る) を戻しておらず、check_default の 6 問は一致したのに noswot・neos-3083819-nubu で道筋が変わっていた (restore は直して push 済み)。影を使う数えは check_default に加えて P58 の早く解ける問題でも DYNCOUNT=0 と比べること。

SWEEP-BRANCH (2026-12-23、b45895d363、sweep_branch.md・`sweep_branch_ana.py`) のふるいから 16〜20 を足した。次点: `LIT_EXPLAIN_BUDGET` 16。`CW_RAMP_*`・`DEGEN_BRANCH`・`LIT_EXPLAIN_BUDGET` は前に「既に成果で動くもの」として外したが、仕組みの中の定数 (真ん中) は判断を変えていたので戻した。数えで分かるのは判断が変わるかまでで、時間への効きは未測定。branch+prop の数えていない値の理由は sweep_branch.md の末尾。

割り当て済み (2026-12-23 17:05、HEAD5) で外したもの: `PROOF_POOL` → AC (PROOFPOOL)、`POOL_CUTS_PER_NODE` → AD (CONFLEVELS)。
割り当て済み (2026-12-23 15:49、HEAD5) で外したもの: `CONFLICT_LEVELS` → AA (CONFLEVELS)、`S3PROP_CONT_FRAC` → AB (TABROWS)。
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
