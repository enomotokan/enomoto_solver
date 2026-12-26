# 決め打ちの値を成果型にして取り除けるかの仕分け (2026-12-23 作成、2026-12-24 に利用者の方針で書き方を変更)

- 作った日: 2026-12-23 (FVQq の依頼)。計測・build・コミットはしていない。src は名前の確かめに grep しただけ。
- 問い: 利用者「決め打ちの値を成果型にして取り除けぬか」。方針 (2026-12-24、HEAD5 経由): **「なくせる値はギリギリまでなくして成果型にしたい」**。
- 材料 (すべてこのディレクトリ): README.md §4・§5 の表 (A〜AD・K2) と「成果版にできない型 (a)〜(d)」、queue.md、4 領域のふるい sweep_cuts.md・sweep_lp.md・sweep_branch.md・sweep_pre.md、
  unhandled.tsv (212 行)、段 1 の一覧 stage1_FVQq_{cuts,lp,branch,prop_lcg}.md・stage1_HNG2.md、段 2 の stage2.md・stage2_HNG2*.md、dc.md の訂正の節、候補ごとの記録
  (conflen・confbudget・treesep・strongbr・poolprop・cutcount・heurbudget・sbiter・lnscall・submipgate・prrepeat・cutloop・sbiter_n・submipcap・nodelpcap・rstq・domfrac・probe0・
  edgecap・lpspeed・symcap・sbquot・nodecuts・tabrows・conflevels・s3prop・proofpool・poolcuts・highsmaxpar・rootcap・ceil_cuts)。
- この文書の外から受けた結果 (HEAD5 経由、2026-12-24。手元のファイルでは確かめていない):
  - `CW_RAMP_MID`: Eug の計測で 0.345・1.38 のどちらでも比 約 0.96、区間が 1 をまたぐ (analysis/nodesep_20261222/res_cwmid.jsonl。この機械にはまだ無い) → なくせるか試す側。
  - `PATH_AGG_MAX_LEN` 6: 3・12 とも遅い側、12 は 1.134 [1.041, 1.235] → 残す。`NODE_CUT_MAXLEN_MIN` 50: 25・100 とも 0.998・1.009、天井 0.964 [0.896, 1.026] → なくせるか試す側
    (ceil_cuts.md の手元の版はまだ「計測中」)。
- カットの領域の束は SWEEP-CUTS が作る。ここではカットの値は一覧に載せるまでで、束の案はカット以外を厚くした。

## 0. 仕分けの決め方

- **初めの扱いは「なくす・成果型にする」**。残す側は (4) 型 (a)〜(c) と (5) 数値・停止・記憶の安全の値だけで、残す理由と根拠 (記録の節と数字) を書いた。
  根拠の記録がない値は残す側に入れず §6「なくす・成果型の候補 (根拠なし)」に入れた。
- 区分:
  1. **(1) 成果型にする** (§2): 成果 ÷ 手間で決める形にできる見込みがあるもの。値ごとに仕組みを作らず、共通の部品で扱える群に分けた。
  2. **(2) ほかの仕組みに含める・片方に固定して値ごとなくす** (§3)。
  3. **(3) 型 (d)** (§4): 半分・2 倍で判断がほぼ変わらないもの。方針により「残す」でなく「なくす」へ回す。
     (3A) 門ごと外しても道筋が変わらない見込み (既定の道で通らない・P58 で一度も効かない・ほかの値に隠れる) → 束 A。(3B) 外すと道筋が変わる → 束 B。
  4. **(4) 残す: 型 (a) 反実仮想・(b) 得がいつも 0 に近い・(c) 手間が小さく道筋の変化で決まる** (§5)。「(c) の見込み」とだけあり腕の比べがないものは入れず §6 に回した。
  5. **(5) 残す: 数値の安全** (許容誤差・停止の保証・記憶の上限・手間の時計の定義・ふだん届かない時間の安全網) (§5.5)。
- 「道筋が変わるか」の列: `変わらない見込み` = コードの読みで既定の道を通らない、または P58 1T 種 1 の数えで外す側の当たりが 0 回 (P58 の外では効くかもしれない)。
  `変わる` = 数えで判断が変わる回がある。`未確認` = 数えがない。残す側は `—`。
- 同じ値が記録で違う扱いのときは新しい (後で訂正した) 記録を採り、§7 に並べた。
- 数え方: 表の 1 行を 1 つと数えた (同じ判断を決める組 `A`・`B` は 1 行)。領域は cuts / lp / branch (分枝・ノード選び・潜り・伝播・LCG・節の共有) / pre (前処理・根の段・解探し)。

## 1. 数のまとめ

| 区分 | 数 (行) | 主な例 |
|---|--:|---|
| (1) 成果型にする | 35 | LP の道の切り替え (`U_HYPER_ABORT_FRACTION` ほか。成果型にせず済み、G1 の行)・`EXT_CUTOFF_EVERY`・`DEGEN_BRANCH=l` の 0.8・`est_of` 0.5・`HY_DYNW_MULT`・LCG の減衰 0.95・`RRC_RATE`・4T の同期の間隔 |
| (2) 含める・固定してなくす | 14 | `D2B_AGE` → ROWKEEP、`FIXPOINT_RELTOL` → 1e-9、木のランダム丸めの予算、`SHIFTPROP_BACKTRACKS`、`scip_heur_ok`、`CUT_MIN_ROUNDS` → CUTFLAT、`restart_expected` → ROOTRESTART2 の式 |
| (3A) 型 (d)・道筋が変わらない見込み (束 A) | 72 | 既定の道で通らない 44 (`SYNTH_CLOCK_*`・`CHUZR_SHORTLIST_AUTO_*`・`PREPAR_*`・`LP_PROBE_*`・`CUTSEL_FC_*`)、一度も効かない・隠れる 28 (`LIFTSPP_GROW`・`PARALLEL_KEPT_TRIES`・`CONFLICT_TIME_FRAC`・`MUSHAGG_*`) |
| (3B) 型 (d)・道筋が変わる (束 B) | 75 (うちカット 20) | ノードの LP の上限・`FT_MAX_UPDATES`・`DOMAIN_PROP_WORK_MULT`・`CUTPOOL_PROP_*`・前処理の STRIKES・`WC_*`・`S3GAP`・ramp の定数と `CW_RAMP_MID`・`ROOT_MAX_CUTS`・`NODE_CUT_MAXLEN_MIN` |
| (4) 残す (型 a・b・c) | 42 | (a) `CUT_STALL`・サブ MIP の門・`PROOF_POOL`、(b) 根のダイビング・FP の予算・`PRESOLVE_WORK_PROBE0`、(c) 衝突の節の長さ・`SB_QUOT`・`S3PROP_CONT_FRAC`・`PATH_AGG_MAX_LEN` |
| (5) 残す (数値・停止・記憶の安全) | 49 | `FEASTOL` 1e-6・`HUGE_ACT` 1e15・単体法の許容誤差の群・停滞と巡回の上限・`TAB_MEMCAP`・`MEM2_FRAC`/`MEMCAP_*`・`DOMCOL_PAIRS` (nw04)・手間の時計の定義 |
| §6 根拠の記録がなかった値 | 30 | 2026-12-24 に数えて走らせた。消した 1 組、束 `b6`・`b7` に入れた値、残す値、未定 (`CLIQUE_SIG_*`) に分けた。この表の合計は分ける前の数 |
| 未分類 (判断できない) | 3 | 内点法・クロスオーバーの値 (P58 1T で呼ばれない)、`run:2.0` (記録が食い違う)、`OUTCOME_MIN_NODES` (効いているが型も成果型の案も記録にない) |

- 合計 320 行。群の行 (例「単体法の許容誤差の群」約 35 個、HCM の 4 つ) は 1 行と数えたので、値の個数はこれより多い。段 1 の一覧 (約 600 行) と unhandled.tsv の 212 行を名前でまとめた数で、段 1 の行数とは合わない。
- 方針に合わせた読み: **なくす側 ((1)・(2)・(3A)・(3B)・§6) は 226 行**、残す側 ((4)・(5)) は 91 行、未分類 3。
- カットの値 (cuts) は各区分に載せた (束は SWEEP-CUTS が作る)。束 B の 75 のうちカット以外は B1〜B5 の 55。

## 2. (1) 成果型にする: 共通の部品ごとの群

部品は 2 つにまとめられる見込み。値ごとに新しい仕組みを作らない。

- **部品 P1「道ごとの実測の手間の比べ」**: 道筋が同じで秒だけが変わる切り替え。両方の道を少し試して安い方を選び続け、外れたら試し直す。今ある LUWARM の `dyn`
  (lpspeed.md 4 節、1 反復あたりの LU の手間で決める) と同じ形。判断を手間の時計の数え (synth_tick) に入れない形にすれば、道筋も手間の時計もビット一致のまま。
- **部品 P2「成果 ÷ 手間の記録と、続ける・止める・配る」**: 単位 (ラウンド・回・区切り) ごとに (成果, 手間) を記録し、最後の単位の成果 ÷ 手間が平均を下回ったら止める・予算を回す。
  今ある ROWKEEP (持つ手間と戻す手間)・CUTFLAT (根のカット)・STAGEEFF (根の段)・PLSB (分枝の利得の分布)・CLAUSELEN (長さの区切りの使われた回数)・
  ROOTRESTART2 の式 (縮み × 残りの手間 ≥ 再スタートの手間) がこの形。**含め先はこの中から選ぶ**。

| 値 | 領域 | 今の値 | 外した形 (含め先) | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| G1 (済み 2026-12-24) 15 値のうち 10 個 | lp | — | なくした・まとめた (成果型にはしない)。超疎の境 6 つ → `HYPER_DENSITY` 0.10、`XB_LIST_DENSITY` → `EXPECTED_DENSE_FRACTION` 0.35、`DENSE_ETA_FRACTION`・`DENSE_RHS_FRACTION` → `DENSE_FRACTION` 0.4、`PRICE_LIST_DENSITY`・`PRICE_DENSE_RESULT_RATIO`・`CHUZR_HEAP_ADAPTIVE_MIN_M`・`_RATIO` は消した | 変わらない (P58 で確かめた) | — | sweep_lp.md 7・8 節 |
| G1 残り `HYPER_DENSITY`・`EXPECTED_DENSE_FRACTION` | lp | 0.10・0.35 | なし | 変わる (手間の数え方・足す順) | 2 つの道の切り替えの境。片方の道だけにすると命令数が増えるか道筋が変わる | 同 7・8 節 |
| G1 残り `SPARSE_PATH_MIN_M`・`DENSE_FRACTION`・`PARTIAL_TAU_EDGE_FRACTION` | lp | 300・0.4・0.25 | 束 B1: 行数の境を外す・密 eta と右辺の門をやめる・0.10 に含める | 変わる (P58 で 3 問・1 問と 13 問・1 問) | — | 同 8 節 |
| G2 `ENOMOTO_T_EXT_CUTOFF_EVERY` | lp | 8 | P2: 推定の下界の伸びが打ち切り値を越えた反復で検査、空振りは検査と 1 反復の手間の釣り合いで延ばす (固定の 8 がなくなる) | 変わる | — | sweep_lp.md 6 節: 越えた後の反復 6.7%・検査 LP の 3.4%、問題ごとの最良で LP の 3%・予測で 7% が天井。止めるかは正しい検査だけで決める |
| G2 `PIVOT_SEARCH_LIMIT` | lp | 64 | P2 (分解の手間 ÷ fill の減り) | 変わる | — | sweep_lp.md 3 節 5: 2195 万回、15.0%・22.1%。分解は全体の 0.75% (型 (b) の恐れ、queue.md 5) |
| G2 `REBUILD_FILL_LIMIT` | lp | 1.25 | P2 (今ある REUSE の成否の後退に含める) | 変わる | — | sweep_lp.md 次点: 1.79 万回の 23% が fill で断られる、試しは全体の 0.39% |
| G3 MPSEP の `P0`・`NV` (と `EXTRA`・`MAXPAR`) | cuts | 8・1 (5・0.3) | P2 (入れ替えの手間 TICKS `m` ÷ 別枠の張り付き) | 変わる | — | sweep_cuts.md 5 節 5: 通るのは 11 問・59 ラウンド、別枠 43〜68% が変わる (弱い、型 (d) に近い) |
| G3 `CLIQUE_EXTEND_MIN_FRAC` | cuts | 0.5 | P2 (延ばしたカットの張り付き)。比べで (c) なら (4) へ | 変わる | — | sweep_cuts.md 5 節の次点: 印 25〜28% (14〜16/25 問)、(c) の見込み |
| G3 `MCF_CLUSTERS` | cuts | 5 | P2 | 変わる | — | sweep_cuts.md 3.1: 判定 11 問、0.15・0.19 |
| G4 `DEGEN_BRANCH=l` の真ん中 | branch | 0.8 | P2 (退化の区間で選んだ列の両側の伸び ÷ 手間)。今ある DEGEN_BRANCH の中 | 変わる | — | sweep_branch.md 1 位: 12/32 問 (half だけ 9・dbl だけ 2)、4T も同じ形。Ei45 が analysis/brceil_20261223 で天井を計測中 |
| G4 `est_of` の推定値の重み | branch | 0.5 | P2 (取ったノードの潜りの暫定解の率・刈られるまでの手間) | 変わる | — | sweep_branch.md 2 位: 29/30 問・取り出しの 7 割で別のノード、比べの記録なし |
| G4 `HY_DYNW_MULT` | branch | 1 | P2 (葉の閉じ方の比、既に数えている) | 変わる | — | sweep_branch.md 3 位: 13/32 問、過去の ×0.1/×10 で速い側が割れた。brceil で計測中 |
| G4 LCG の活動度の減衰 | branch | 0.95 | P2 (LCGBANK の区切りごとの衝突あたりの使われた節) | 変わる | — | sweep_branch.md 5 位: 30/51 問、4T 31/32 |
| G4 `LIT_EXPLAIN_BUDGET` | branch | 16 × σ | 予算なし (値ごとなくす) を先に見て、だめなら P2 | 変わる | — | sweep_branch.md 次点: 10/23 問。過去の測りで 16 と予算なしのノード数が同じ (bnatt400 625/625) |
| G5 `RRC_RATE` | pre | 0.5 | P2 (RENS・RINS と同じ固定率の記録 `subfix_target`) | 変わる | — | sweep_pre.md 1 節 1: 43 回中 30 回 (25 問) が上限で止まる。この段は 57 回で解 19 |
| G5 `PROBE_PASS_FRAC` (= `probe:0.01`) | pre | 0.01 | P2 (巡ごとの固定 ÷ 手間、STAGEEFF の形) | 変わる | — | sweep_pre.md 次点: 主 14 問・サブ 20 問で次の巡へ |
| G5 `GAP1_PROBE_ITERMULT` | pre | 2.0 | P2 (SBCAPLB と同じ止めた時点の下界で、伸び ÷ 反復) | 変わる | — | sweep_pre.md 次点: 当たり 5.4% (8 問)、半分なら 11% (18 問) |
| G5 `OBJPROBE_RR_GAP`・`_RR_ROUNDS`・`_RR_TIME_FRAC` | pre | 0.02・10・0.02 | P2 (ラウンドの解・改善 ÷ 手間)。(c) なら (4) へ | 変わる | — | queue.md 21・sweep_pre.md 6 節: ROUNDS で止まる 54% (36 問)・GAP 91% (51 問)。`OBJPROBE r` 531 ラウンドで解 26。J と同じく (c) の恐れ |
| G5 `LIFTSPP_ROWLEN` | pre | — | P2 (持ち上げたカットの使われた率) | 変わる | — | sweep_pre.md 6 節: 主 12 問だけ通り half 7.9% (11 問)、成果は未測 |
| G5 `FOLD_MAX_RATIO` | pre | — | P2 | 変わる | — | 同: 当たり 70% (55 問)、half 27% |
| G5 `SUBMIP_NODES_ROOT`・`_TREE` | pre | — | P2 (サブ MIP を成果で止める OUTCOME に含める) | 変わる | — | 同: 当たり 8 問・6 問 |
| G5 `PRE1T_FJ` (`ENOMOTO_T_MIP_PRE1T_FJ_MAX` 5.0 秒の窓) | pre | 5.0 | 残す (2026-12-24、CONFLEVELS) | 変わる | 「それまでの前処理の手間と同じだけ」の窓に替える形では外せない: P58 + coll2017 (1T 種 1) で段が回った 106 問のうち解あり 89 件の 49 件を失う (前処理が 0.1 秒以下の小さい問題が多い)。減るのは解の出ない 17 問の合計 26.2 → 10.2 CPU 秒だけ。机上の数えで、違反の減り方で止める形などは未試験 (analysis/tickscan_20261224/README.md 2 節・pre1t_ana.py) | 同: 64 回中 54 回で窓の内に解、当たり 10 問 |
| G6 `TREE_SYNC_EVERY`・`TREE_PC_SYNC` (4T) | branch | 64・16 | P2 (同期の手間 ÷ 受け取った擬似費用・節で変わった分枝) | 変わる | — | sweep_branch.md 4T: half 92.8%/68.1% (26〜27 問)。4T だけで方針により後回し |
| G6 `TREE_SHARE_PROOF_USES` (4T) | branch | 3 | P2 (CLAUSELEN の使われた回数) | 変わる | — | 同: 70.6%・56.8% (26 問) |
| G6 `TREE_BALANCE_EVERY`・`_Q` (4T) | branch | 32・0.2 | P2 | 変わる | — | 同: 10% 以上 14 問・18 問 |
| G6 `TREE_LOCAL_CAP`・渡す個数 (4T) | branch | 1000・待ち行列の半分 | P2 | 変わる | — | 同: 12 問・7 問 |
| G6 LCG の再スタートの単位 (Luby) | branch | 100 衝突 | P2 (LCGBANK の区切り) | 変わる | — | sweep_branch.md: 1T は 10 問、4T 31/31 問 (4T 寄り) |


## 3. (2) ほかの仕組みに含める・片方に固定して値ごとなくす

| 値 | 領域 | 今の値 | 外した形 (固定・含め先) | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `D2B_AGE` | cuts | 5 | ROWKEEP の H ≥ B (持つ手間と戻す手間) に含める。新しい閾値は要らない | 変わる | — | sweep_cuts.md 5 節 3: 印 half 34%・dbl 27% (26〜27/29 問)。d2bage/ に 6 問 × 種 3 の腕 (2・5・10・inf) の結果があり、記録はまだない (GGo5) |
| `CUT_AGE_LIMIT`・`_PER_ROW`・`_MIN` | cuts | 300・0.5 × 行・30 | サブ MIP も ROWKEEP にすれば値ごと消える (**この文書の推論**、記録に案はない) | 変わる (サブ MIP) | — | queue.md 末尾: 既定の ROWKEEP の本体の木では使わず、使うのはサブ MIP と ROWKEEP=0・診断だけ |
| `HCM_AGE_LIMIT` | cuts | 100 | 同上 | 変わる (サブ MIP) | — | sweep_cuts.md 1 節: ROWKEEP では使わない |
| `CUT_MIN_ROUNDS` | cuts | 8 | CUTFLAT に含める | 変わる | — | stage1_FVQq_cuts.md: CUTFLAT の `a` は目的値が動かなければこれを待たずに止める。queue.md 22 |
| `CUT_TIME_FRAC` | cuts | 0.1 | CUTFLAT に含め、時間は全体の安全網 (§5.5) だけにする | 変わる | — | stage2.md: time_cap 9/63 本 (14%)、直前 3 ラウンドの伸び中央値 0.016。queue.md 22 は型 (a)・(d) の恐れ |
| `CUT_LP_WORK`・`CUT_LP_WORK_PREV`・ROBUST の `WIN`/`FRAC`・`CUTLPCAP_AMIN`・LP の失敗の回数 2 | cuts | 0.1 × 根の反復ほか | `CUTLPCAP_CMULT` の 1 つの上限 (§5.5) に一本化 | 変わらない見込み | — | sweep_cuts.md 1 節・3.2: `CUT_LP_WORK` は CMULT に覆われ、ほかは 1 回も変わらない (根のカットの LP 1372 回すべて最適、反復は最大で上限の 55%) |
| `FIXPOINT_RELTOL` | pre | 1e-3 | ほかの所の 1e-9 にそろえる | 変わる (ごく少し) | — | sweep_pre.md 1 節 2・6 節: half・2 倍で 0 回、1e-9 で主 1 回・サブ 4 回 (4 問、5/3548) |
| 木のランダム丸めの予算 `/20 + 10000` (`TREE_RR_BUDGET`) | pre | 反復の累計/20 + 10000 | 外側の木では回さず、サブ MIP では予算なし | 変わる | — | sweep_pre.md 1 節 4: 外側 14785 回で成功 7 (0.05%、3 問)、予算は 21 問で尽きる。サブ MIP は成功 3.7%、予算は尽きない。手間は全体の約 0.4% (最大 swath1 2.9%) |
| `RR_TRIES` | pre | — | 上と一緒に決める | 変わる | — | sweep_pre.md 6 節: 「候補 4 と同じ」(主 100%・サブ 92% が使い切る) |
| `SHIFTPROP_BACKTRACKS` | pre | 20 | 伝播の手間の上限 (`work_cap:20×非零+1e6`、§5.5) だけにする | 変わる | — | sweep_pre.md 1 節 3: サブ MIP 139 回の 56% (17 問)・外側 4 回の全部が上限であきらめる、手間の上限に届いたのは 3 回 |
| `scip_heur_ok` (`SCIP_HEUR_GAP`) | pre | 0.01 | 暫定解がないときだけ locks・clique・vbounds を回す | 変わる | — | sweep_pre.md 1 節 5: 外側で計 10.0 秒・解 2 (どちらも約 1 秒後に RINS が上書き)、サブ MIP 38 問で判断を分ける |
| `DENSE_DENSITY` | pre | 0.03 | 常に疎に固定 | 変わる | — | sweep_pre.md 次点: 14 問 30 秒で 4 問の道筋が変わる (c)。neos-860300 は常に疎で 28 秒で最適 (種 1 だけ) |
| `restart_expected` (4T、ROOTSTOP b・w) | pre | 0.01 | ROOTRESTART2 の式 `rr2_e_now` | 変わる (4T だけ) | — | rstq.md 1 節 (ii)・README §5 Q: 値なしに置き換えられるが、頻度が小さく 4T の揺れに埋もれる見込みで作っていない |
| `DOMCOL_REPRESOLVE_FRAC` | pre | — | `DOMCOL_MIN_FRAC` (§5、残す) と同じ判断に含める | 未確認 | — | queue.md「外したもの」で R と同じ扱い、単独の数えなし |

## 4. (3) 型 (d): なくす束

### 4.1 束 A: 消しても道筋が変わらない見込み (3A)

注意 (SWEEP-BRANCH、2026-12-24): 数えが外側の木・主のスレッドだけ (`inc_main`・`main_on`・`b_*` など、サブ MIP を除く) の値は、0 回でも「外して同じ」の証拠にならない。A の値は消す前に、外した形を直接走らせて道筋 (ノード数) を比べること。この注意で `PLUNGE_DEPTH_MAX` を残す側へ、`PROP_FIXPOINT_PASSES` を B2 へ、`FIXMORE_ROUNDS`・`HO2_GOBJ_PASSES` を残す側 (停止の安全) へ移した。

確かめ (A の全束で共通): check_default の 6 問の一致、P58 の早く解ける問題 (sweep_cuts の 34 問・sweep_branch の 41 問) で状態・ノード数・目的値の一致、fuzz 1T/4T。
A2 (P58 で一度も効かない) は P58 の外の重い問題 (nw04・ex10・dano3_5・cvs16r128-89 など) を数問足し、1T でノード数の一致を見る。

**A1 既定の道で通らない** (44 行)。消すのは値だけでなく、その値を読む既定でない枝 (環境変数の別の文字) ごと。枝を残すなら値も残る。

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `CUTSEL_FC_MIN_REL`・`_MAXPAR` | cuts | 0.0・0.9 | 枝ごと消す | 変わらない見込み | — | sweep_cuts.md 1 節: 既定の `CUTSEL_HSCORE` `au` が HiGHS の点数に回す、数えも 0 回 |
| zerohalf の `MIN_VIOL` | cuts | 0.1 | 同 | 変わらない見込み | — | 同: `NO_ZEROHALF` の既定 `1`、0 回 |
| `MPSEP_ALPHA` | cuts | — | 同 | 変わらない見込み | — | 同: 既定の文字に無い |
| `TAB_FILL_MULT`・fill の予算 | cuts | 1 | 同 | 変わらない見込み | — | README §5 Z・tabrows.md: HiGHS の行の選び方の中だけ |
| `BG_CUTS_STALL` (4T) | cuts | 20 | 同 | 変わらない見込み | — | sweep_cuts.md 4 節: `BG_CUTS=heavy` の写しだけ |
| `BG_CUTS_WAIT_WIN`・`_EPS`・`_MULT`・`_FRAC` (4T) | cuts | 5・1e-4 ほか | 同 | 変わらない見込み | — | 同 1・4 節: 既定の `BG_CUTS_DETERM` `c` では読まない |
| σ ≥ 0.5 で HiGHS 式の衝突の点数へ切り替える (`ramphcs`) | branch | 0.5 | 同 | 変わらない見込み | — | sweep_branch.md (2026-12-23 訂正): 既定で `CONFLICT_WEIGHT_RAMP_HCS` が入る |
| `hybrid_x` の打ち切りの率の床 | branch | 0.01 | 消す (後の床 0.1 だけ) | 変わらない見込み | — | sweep_branch.md 末尾: 0.1 に隠れる |
| `lcg_use_share` | branch | — | 枝ごと消す | 変わらない見込み | — | 同: LCGBANK `y`・LCGTHREAD `p` だけ |
| `ENOMOTO_MIP_HSTREE` の値 | branch | — | 同 | 変わらない見込み | — | README §2: 不採用で消す予定 (treeinc_20261222 §11.5) |
| `SYNTH_CLOCK_MIN_UPDATES` | lp | 50 | 同 | 変わらない見込み | — | sweep_lp.md 4.1: 再分解は `LU_REFAC_BAL=k` の釣り合い |
| `SYNTH_CLOCK_LARGE_M`・`_LARGE_REF_M` | lp | 10000・2000 | 同 | 変わらない見込み | — | 同 |
| `SYNTH_CLOCK_DENSE_FRACTION`・`_MID_TAU_FRACTION`・`_MID_REF_MULT` | lp | 0.3・0.002・4.0 | 同 | 変わらない見込み | — | 同 |
| `TICK_BUILD_*` | lp | — | 同 | 変わらない見込み | — | 同 |
| `XB_CHECK_FULL_EVERY` | lp | 5 | 同 | 変わらない見込み | — | 同: 標本の検査が既定で切 |
| `CHUZR_SHORTLIST_AUTO_K`・`_DIV`・`_K_MAX` | lp | 64・64・512 | 同 | 変わらない見込み | — | 同: 遅延ヒープを使う |
| `CHUZR_SHORTLIST_MIN_POOL_FACTOR`・`_MAX_LEN_FACTOR`・`_MAX_LEN_SLACK` | lp | 4・4・64 | 同 | 変わらない見込み | — | 同 |
| `PARTIAL_TAU_COST_EMA`・`_PROBE`・`_PROBE_MAX` | lp | — | 同 | 変わらない見込み | — | 同: `PARTIAL_TAU_ADAPTIVE` が既定で切 |
| `PARTIAL_PRICING_THRESHOLD`・`_GROUPS` | lp | 300・10 | 同 | 変わらない見込み | — | 同: `run_phase` の中だけ |
| `*_SCALE_MIN_RANGE` | lp | — | 同 | 変わらない見込み | — | 同: 均衡の改善の係数で決める |
| `XO_MEGIDDO_TIME_FACTOR`・`XO_REPAIR_TIME_FACTOR` | lp | 2.0・2.0 | 同 | 変わらない見込み | — | 同: G5SEQ の道では上限なし |
| `RESTART_FAC`・`EARLY_RESTART_FRAC` | pre | 0.025・0.025 | 消す (0.01 に置き換わっている) | 変わらない見込み | — | rstq.md 1 節: 既定の `RSTLOOSE` `t` で 0.01 に置き換わる |
| `ENUM_ADAPT_ROWS`・`_MID` | pre | — | 枝ごと消す | 変わらない見込み | — | sweep_pre.md 6 節: 判定 0 |
| `FIXPOINT_RELTOL_PRR` | pre | — | 同 | 変わらない見込み | — | 同 |
| `FJ_POOR_GAP` | pre | — | 同 | 変わらない見込み | — | 同 |
| `WC_LOCKFILL` | pre | — | 同 | 変わらない見込み | — | 同 |
| `WC_CAPFIX` | pre | — | 同 | 変わらない見込み | — | 同 |
| `lp_probe:200〜2000` | pre | — | 同 | 変わらない見込み | — | sweep_pre.md 5 節: コードの読み |
| `ENUM_ROWS`・`ENUM_FAILS` | pre | — | 同 | 変わらない見込み | — | 同 |
| `FJ_LP_REPAIR_MAX_VIOL` | pre | — | 同 | 変わらない見込み | — | 同 |
| OBJPROBE の `p` の側の値 (sweep_pre.md 5 節の挙げたもの) | pre | — | 同 | 変わらない見込み | — | 同 |
| `CLQPRB_G_MIN`・`CLQPRB_S_RHO` | pre | 1・2.0 | 同 | 変わらない見込み | — | stage2_HNG2.md 段 1 の訂正: 主は PRELCG `P` が置き換え、サブ MIP は `!submip` で切れる |
| `PREPAR_BLOCKS`・`_BSZ`・`_BSZ_MAX`・`_BSZ_WORK_MAX` | pre | 4・8・32・64 | 同 | 変わらない見込み | — | 同 |
| `PREPAR_CLONE_MULT` (と裸の 16) | pre | 0.25 | 同 | 変わらない見込み | — | 同 |
| `PREPAR_EQ_BSZ`・`PREPAR_LP_BSZ_MAX` | pre | 32・16 | 同 | 変わらない見込み | — | 同 |
| `probe:32` (倍々で 1024) | pre | 32 | 同 | 変わらない見込み | — | 同 |
| `PRESOLVE_WORK_EQUIV2` (と裸の `w/5`) | pre | 5.0e7 | 同 | 変わらない見込み | — | 同 (EQUIV2 の全部) |
| `EQUIV2_PWORK_CAP`・`_GIVEUP` | pre | 5.0e8・1.0e8 | 同 | 変わらない見込み | — | 同 |
| `PROBE_EQUIV2_MIN_FRAC` | pre | 0.05 | 同 | 変わらない見込み | — | 同 |
| `PRESOLVE_WORK_LP` | pre | 1.25e9 | 同 | 変わらない見込み | — | 同: ROOTLPP の既定 `twx` の `x` で呼ばれない (ログでも 0 回) |
| `LP_PROBE_ITER_MULT` (と + 5000) | pre | 2.0 | 同 | 変わらない見込み | — | 同 |
| `LP_PROBE_PASSES` | pre | 3 | 同 | 変わらない見込み | — | 同 |
| `PRESOLVE_WORK_LP_GIVEUP`・`_GIVEUP_COLS`・隠れた `LP_PROBE_GIVEUP` 20・`LP_PROBE_GIVEUP_TIME_MULT` | pre | 2.0e7・8・20・1.0 | 同 | 変わらない見込み | — | 同 |
| `PRESOLVE_WORK_LP_BASIS` (と `LP_PROBE_BASIS_SECS`) | pre | 1.5e8 | 同 | 変わらない見込み | — | 同 |

**A2 P58 で一度も効かない・ほかの値に隠れる** (28 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `LIFTSPP_GROW` | pre | — | 門ごと外す | 変わらない見込み | — | sweep_pre.md 6 節: 主 64 問・サブ 51 問で 0% |
| `PROBE_PASSES` | pre | — | 同 | 変わらない見込み (サブ half だけ 0.14%・1 問) | — | 同 |
| `PRESOLVE_WORK_PROBE_SUB` | pre | — | 消す (`PROBE_WORK` が先に効く) | 変わらない見込み | — | 同 |
| `PARALLEL_KEPT_TRIES` | pre | — | 門ごと外す | 変わらない見込み | — | 同: 主 428・サブ 11705 回で 0% |
| `SUBFIX_LOW` | pre | — | 同 | 変わらない見込み | — | 同: 一度も下回らない |
| `SUBFIX_TRIES` | pre | — | 同 | 変わらない見込み | — | 同: 一度も届かない |
| `REPROBE_ROUNDS` | pre | — | 同 | 変わらない見込み | — | 同: 4 問 6 回で 0% |
| `PRESOLVE_WORK_BUDGET` | pre | — | 同 | 変わらない見込み | — | queue.md (dc2): 予算で止めた前処理 0/58 |
| 早めの再スタートの関門の 0.01 (`proto_restart_ok`、`RESTART_FIRST_FAC`) | pre | 0.01 | 門ごと外し、ROOTRESTART2 の heur resume check に任せる | 変わらない見込み | — | rstq.md・README §5 Q (i): 関門が閾値で止めた回 0/58 |
| `ROOT_OBJ_PROBE_GIVEUP` | pre | 200 | 同 | 変わらない見込み | — | dc.md J の訂正: 200・400 とも当たらない |
| `CONFLICT_TIME_FRAC` | branch | 0.1 | 同 | 変わらない見込み | — | README §5 B・dc.md: 0/51、P58 で休み 0 |
| 観測がないときの平均 1.0 (列・子の向き) | branch | 1.0 | 消す | 変わらない見込み | — | sweep_branch.md: 0.0%・0.0% |
| `PLUNGE_DEPTH_MAX` | branch | 200 | 残す (A から外した) | 変わる (サブ MIP) | 停止の安全: 外側の木の数え (`b_*`) は 0 回だが、上限なしで直接走らせると 10teams が種 1/2/3 で 3.6/3.0/3.2 → 50.9/10.3/185.4 秒 (最適値は同じ)。サブ MIP では DFSBB が切れていて潜りのノード数の上限 100 が無いため (SWEEP-BRANCH、removable_branch.md) | 同: half でも 0.0% |
| `PROP_FIXPOINT_PASSES` | branch | 10 | B2 へ移す (A から外した) | 変わる (swath1) | — (外すと swath1 の道筋が変わる、removable_branch.md) | 同: 0.1%・0.0%、10% 以上 0 問 |
| `FIXMORE_ROUNDS` | branch | 50 | 残す (A から外した) | 変わらない (41 問) | 停止の安全: 範囲の広い整数列で伝播が終わらなくなるのを止める (removable_branch.md) | 同: 320 回で 0.0% |
| `HO2_GOBJ_PASSES` | branch | 5 | 残す (A から外した) | 変わらない (41 問) | 停止の安全: 同上 | 同: 509 回で 0.0% |
| 再帰の最小化の上限 20 × 組 + 100 | branch | — | 同 | 変わらない見込み | — | 同: 41602 回で 0.0% |
| `PROOF_DENSITY` | branch | 0.5 × 列 + 20 | 同 | 変わらない見込み | — | 同: 判定 0 回 |
| 学習の記録の長さ (4T) | branch | 20000 | 同 | 変わらない見込み | — | 同 4T: 溢れていない |
| `TREE_START_NODES`・`TREE_START` の秒 (4T) | branch | 8・1.0 | 同 | 変わらない見込み | — | 同 4T: 41 回とも一度も当たらない |
| `avg_node_iters` の仮の値 | lp | 1000 | 消す (上下の切りに隠れる) | 変わらない見込み | — | sweep_lp.md 4.4: 強分枝の 500・ノードの 20000 に切られる |
| `FT_BUMP_LIMIT_FACTOR`・`FT_BUMP_LU_RATIO` | lp | 64・3.0 | 門ごと外す | 変わらない見込み | — | sweep_lp.md 4.1: 双対では通らず、主単体法の引き継ぎで通るが当たり 0 |
| `DENSE_SWITCH_AUTO_*` | lp | 10000・32・0.3 | 同 | 変わらない見込み | — | sweep_lp.md 4.3: 切り替え 0、半分・2 倍でも 0 |
| `MUSHAGG_COLS`・`_ROWS`・`_PAIRS` | cuts | 4・200・3000 | 同 | 変わらない見込み | — | sweep_cuts.md 3.2: 1 回も変わらない |
| `CLIQUE_EXTEND_MAX` (カットの側) | cuts | 1000 | 同 | 変わらない見込み | — | 同: 根 14 問で 0 (前処理の側は B3、§7) |
| `ROOT_CUT_HIGHS_MAX_CUTS` | cuts | 1000 | 同 | 変わらない見込み | — | 同: 0 |
| `TREE_SEP_DENSITY_COLS` | cuts | 0.05 × 列 | 同 | 変わらない見込み | — | 同: 0 |
| `BG_CUTS_LP_WORK_MIN` (4T) | cuts | 2000 | 同 | 変わらない見込み | — | sweep_cuts.md 4 節: 460 回で打ち切り 0 |


### 4.2 束 B: 消すと道筋が変わるもの (3B と (2) の一部)

確かめ (B の全束で共通): 束ごとに印の環境変数 (例 `ENOMOTO_MIP_RMD=<束の文字>`、既定は切) を 1 つ足し、束の値を一度に「門を外す / 片側に固定」した形にする。
P58 1T・4T × 種 1〜3 で (秒 + 10) の相乗平均の比 (README §4: 区間がまたぐだけでは言わず値そのもの、道筋が同じ組を 1 とした比も並べる) が **1.00 付近以下** なら採る。
1 を超えたら束を半分に割って遅れの元を探す。解けた数・誤答も見る。各束は 1 人の担当に渡せる大きさ (10 個前後)。並びは危なくない順 (判断が変わる回の少ない順)。

**B1 LP の (d)** — 判断が変わるのは 100 万回に数回 (9 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `FT_MAX_UPDATES_FACTOR`・`_FLOOR` | lp | 3.0・300 | 上限を外し、再分解は `LU_REFAC_BAL=k` の釣り合いだけ | 変わる (2 回) | — | sweep_lp.md 4.3: 上限に 2 回、半分に 31 回 (全 1537 万反復) |
| ノードの LP の反復の上限 `10 × avg_node_iters`・20000 | lp | 10 倍・2 万 | 手間の上限 (次の行) だけにする | 変わる (1 回) | — | 同: 109 万ノードで上限 1 回 (mas76) |
| ノードの LP の手間の上限 `50 × node_lp_ticks`・0.5e9 と秒の 50 倍・0.5 | lp | 50 倍 | 全体の期限 (§5.5) だけにする | 変わる (100 万回に 2〜3 回) | — | nodelpcap.md・README §5 P: 失う下界は 0、`nodelp_cap` は mc11 の 1 回 (sweep_lp 4.3) |
| `CHUZC1_TOPK`・`_MIN_CANDS` | lp | 128・1024 | 外す | 変わる | — | sweep_lp.md 4.3: 5250 回中 64 以上で止まったのは 31 回・12 問 |
| `CHUZC1_FAST_PROBE` | lp | 64 | 外す | 変わる | — | 同: ns1116954 だけ |
| `PREFETCH_*`・`PARTIAL_TAU_MIN_M`・`FLIP_TRACK_MIN_M`・`XB_CHECK_CADENCE_LARGE_*`・`CHUZR_SHORTLIST_AUTO_MIN_M` | lp | 5000〜2 万 | 境をなくし片方の道に固定 (どちらかは束の中で決める) | 変わる | — | 同: 境に入る反復があるのは 7 問 (全反復の 1.7%) |
| 尺度の行の下限 `*_SCALE_MIN_M` | lp | 10000 | 外す | 変わる | — | 同: 尺度つきは 3 問・5 回 |
| `G5SEQ_SIZE`・`G5SEQ_C` | lp | 50000・— | 外す | 変わる (1 回) | — | 同: 上限に届いた回 0、半分以上 1 回 (mzzv42z)。sweep_pre も 1 問 |
| `SYNTH_CLOCK_FACTOR`・`NODELP_HEAVY`・`NODELP_BG_MIN` | lp | 16・100・16 | 固定の値に代えて LUWARM `dyn` の側に寄せるか、外す | 変わる | — | README §5 U・lpspeed.md 4.1: 型 (d) で閉じた (HEAD5) |

**B2 伝播・衝突の (d)** (10 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `DOMAIN_PROP_WORK_MULT`・下駄 100000 | branch | — | 外す (全体の期限だけ) | 変わる (0.04%) | — | queue.md dc2: 8/57 問・呼び出しの 0.04% |
| `CONFLICT_WORK` | branch | — | 外す | 変わる (0.69%) | — | 同: 8/57 問・9 割が eil33-2 |
| 解析の組の上限 `4 × max_len + 100` | branch | — | 外す | 変わる | — | sweep_branch.md: 1.9%・0.0%、10% 以上 1 問 |
| 旧形の解析の長さ `CONFLICT_LEN`・`_MAXLEN` | branch | — | 外す | 変わる (3 問) | — | 同 |
| `CONFLICT_ROW_MAXLEN` | branch | 50 | 外す | 変わる | — | 同: P58 で判定 25 回 |
| `CUTPOOL_PROP_TRIAL`・`_MIN_RATE` | branch | 1000・0.01 | 試しの門を外し常に回すか、効き目 0 の問題で止める片側に固定 | 変わる | — | README §5 E・poolprop.md: MIN_RATE の半分・2 倍で道筋が変わったのは mas76 だけ |
| 刈りの重み 10・`CUTPOOL_PROP_PASSES`・`_CONT` | branch | 10・2・0.1 | 外す | 変わる | — | queue.md「外したもの」(E) |
| `RCSTRONG_KFRAC` | branch | 0.05 | 外す | 変わる | — | sweep_branch.md: 0.4%・0.4% |
| `RCSTRONG_KMAX` | branch | 2000 | 外す | 変わる (4 問) | — | 同: 締めの違い 0〜5.4% |
| LCG の `POOL_CAP` | branch | 10000 | 外す (LBD で捨てる仕組みは残す) | 変わる | — | sweep_branch.md: 2.0%・0.0%、上限に届かない (§7) |

**B3 前処理の (d)** (11 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `DOUBLETON_STRIKES`・`PARALLELCOLS_STRIKES`・`EQPROP_ROUNDS` | pre | — | 止めを外す | 変わる (2/58 問) | — | queue.md (prelatch): 3 つとも 1e6 で削減が変わったのは 2/58 問、時間の比 1.000 (1T 種 1 だけ確かめ済み) |
| `CLQ_ROW_LITS` | pre | — | 外す | 変わる | — | sweep_pre.md 6 節: 0.1% (4 問) |
| `CLQ_ROW_EDGES` | pre | — | 外す | 変わる | — | 同: 0.37% (4〜7 問) |
| `CLIQUE_EXTEND_MAX` (前処理の側) | pre | — | 外す | 変わる | — | 同: 0.017% (2 問) |
| `PROBE_EQUIV_ROUNDS` | pre | — | 外す | 変わる | — | 同: 2 問 |
| `PROBE_WORK_SUB` | pre | — | 外す | 変わる | — | 同: サブ 2 問 |
| `LARGE_PRESOLVE_ROWS` | pre | — | 外す | 変わる | — | 同: d 寄り (8 問) |
| `FORCEQ_MAXLEN` | pre | — | 外す | 変わる | — | 同: 0.21% (9 問) |
| `ORBPP_MIN_ROWS`・`_MIN_COLS` | pre | — | 外す | 変わる | — | 同: 4 問 |
| `REPROBE_WORK`・`COMP_SYM_TIME` | pre | — | 外す | 変わる | — | 同: 1 問ずつ |
| `PRR_MIN_ROW_FRAC` (と `PROBE_REPRESOLVE_MAX`・`PRR_MIN_FIXED`) | pre | 0.1 | 門を外し常にかけ直す | 変わる (3/58 問) | — | README §5 L・prrepeat.md: 型 (d) (1 問は (c))、捨てる手間は P58 全体で 3.3 秒 |

**B4 解探しの (d)** (11 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `S3GAP` | pre | — | 外す | 変わる | — | sweep_pre.md 6 節: 2 倍で 2 問 |
| `RENS_MORE_GAP`・`_MULT` | pre | — | 外す | 変わる | — | 同: サブ 2 問 |
| `RINS_FILL_MIN` | pre | — | 外す | 変わる | — | 同: 1 問 |
| `RENS_OLD_FILL` | pre | — | 外す | 変わる | — | 同: 外側 4〜5 問 |
| `NOINC_RENS_LOW` | pre | — | 外す | 変わる | — | 同: 6 問 |
| `SUBFIX_NBACK`・`SUBFIX_RETRY_MIN` | pre | — | 外す | 変わる | — | 同: 1 問・5 問 |
| `RRC_LURK`・`IPM_LPGATE` | pre | — | 外す | 変わる | — | 同: 2 問・1 問 |
| `LS_TIME`・`LS_STEPS` | pre | — | 外す | 変わる | — | 同: 4 問 |
| `TWOOPT_PASSES`・`WC_TWOOPT`・`WC_ROUND`・`WC_ROUND_OBJP`・`WC_FIX`・`WC_RRC`・`WC_VB01` | pre | — | 外す (各段の時計の上限は全体の期限に任せる) | 変わる | — | 同: 1〜6 問、0.2〜8% |
| `LOCALMIP_RESTART`・`ALNS_CALLS100`・`OBJP_RR_TIME`・`GAP1_ROUNDS` (= `GAP1_PROBE_ROUNDS`) | pre | 300000・—・—・20 | 外す | 変わる | — | 同: 1〜2 問 |
| `FEAS_FJ_EARLY`・`ROOT_OBJ_PROBE_MIN_CANDS`・`_PASSES`・`feasibility_pump:*`・`fp_stage3_cap` | pre | — | 外す (MIN_CANDS を外すと根の目的のプロービングが走り出す) | 変わる | — | 同 6・5 節: FEAS_FJ_EARLY 2 問、根の目的のプロービングは 66 問すべて skipped、FP は 5 回で解 1 |

**B5 分枝の重み・定数の (d)** — 判断が変わる回が数 % あり、B の中では危ない側 (14 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `CW_RAMP_MID` | branch | 0.69 | 真ん中の値を持たない形 (ramp を外して衝突の重みを一定にするか、σ の割合の中央に置く) を試す。どちらにするかは束で決める | 変わる | — | HEAD5 経由の Eug の計測: 0.345・1.38 とも比 約 0.96、区間が 1 をまたぐ (nodesep_20261222/res_cwmid.jsonl)。sweep_branch.md 4 位: 10/32 問 |
| `DEGEN_BRANCH=l` の傾き | branch | 10 | 段差に固定 (真ん中 0.8 は (1) G4) | 変わる | — | sweep_branch.md: 3.4%・1.0%、10% 以上 5 問 |
| `CONFLICT_WEIGHT_RAMP` | branch | 0.1 | 外す (`CW_RAMP_MID` と一緒に) | 変わる | — | 同: 2.5%・3.8%、3 問 |
| `CW_RAMP_S` | branch | 0.1 | 同 | 変わる | — | 同: 1.5%・2.1%、3 問 |
| `CW_DYN_WINDOW` | branch | 200 | 同 | 変わる | — | 同: 1.7%・1.4%、1 問 |
| r̄ の移動平均の割合 | branch | 0.5 | 同 | 変わる | — | 同: 0.6%・0.8%、0 問 |
| 衝突の点数の増し | branch | 1.02 | 1.0 に固定 (増しなし) か SCIP の値 | 変わる | — | 同: 4.3%・3.5%、4 問 |
| `MINREL` (列・子の向き) | branch | 8 | 外す | 変わる | — | 同: 3.7%・5.1% (5 問)・0.2%・0.3% |
| `HY_PS_FLOOR` | branch | 0.1 | 外す | 変わる | — | 同: 0.4%・0.6% |
| 推論・衝突の s の床 | branch | 0.1 | 外す | 変わる | — | 同: 0.9%・0.9% |
| `HY_INF_W`・`HY_CUT_W` | branch | 1e-4・1e-4 | 0 にする (外すのは半分と別の変更) | 変わる | — | 同: 0.0%〜0.1% |
| 退化で強分枝を省く割合 0.8・比 2.0 (SB_ADAPT の値) | branch | 0.8・2.0 | 外す | 変わる (4 問に集中) | — | 同: 0.7%・7.1% (supportcase26・qnet1・noswot・cvs16r128-89)・0.2%・0.2% |
| 境界の変更をまとめる数 | branch | 5 | 外す | 変わる | — | 同: 全回では 0.05% |
| `GR_AUTO_MIN_FRAC` | pre | 0.01 | 門を外し、一般整数の implied bound カットを形によらず入れる | 変わる | — | README §5 Q: 型 (d) で閉じた (HEAD5)、一度きりの門 |

**B6 カットの (d)** — 束は SWEEP-CUTS が作る。ここでは一覧だけ (20 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `NODE_CUT_MAXLEN_MIN` | cuts | 50 | 外すか片側に固定 (SWEEP-CUTS が決める) | 変わる | — | HEAD5 経由: 25・100 とも 0.998・1.009、天井 0.964 [0.896, 1.026]。sweep_cuts.md 5 節 2: 木 23% |
| `ROOT_MAX_CUTS` | cuts | 50 | 外す (点数の足切りと平行度が本数を決める) | 変わる | — | README §5 F・cutcount.md: 上限まで採るのは 4 問 |
| `NODE_MAX_CUTS` | cuts | 20 | 外す | 変わる | — | README §5 Y・nodecuts.md: 11263 ラウンド中 28 回 (0.25%)。下げる側は未測 |
| `TAB_ROWS_BASE`・`_FRAC` | cuts | — | 外す | 変わる | — | README §5 Z・tabrows.md: 3/58 問・1765 回中 30 回 |
| `CLIQUE_MAX` | cuts | 100 | 外す | 変わる | — | sweep_cuts.md 3.2: 0.05・0.01 |
| `PATH_AGG_MAX_ROW_LEN` | cuts | 500 | 外す | 変わる | — | 同: 0.05・0.01〜0.02 |
| `PATH_STARTS`・`NODE_FC_PATH_STARTS` | cuts | 1000・1000 | 外す | 変わる | — | 同: 0.03・0.00 / 0.01・0.00 |
| `MCF_MAX_AGGS`・`MCF_MAX_CUTS` | cuts | 400・200 | 外す | 変わる | — | 同: 1 問ずつ |
| `MPSEP_GATE_K`・`MPSEP_GATE_R` | cuts | 20・0.5 × 行 | 外す | 変わる | — | 同: 印 1 問・8 問 |
| `MPSEP_STALL_EPS` | cuts | 1e-4 | 外す | 変わる | — | 同: 印 0.02・0.05 |
| `NODECNT_ROOT_PATH` | cuts | 5 | 外す | 変わる | — | 同: 印 3 問 |
| `FC_ROW_FRAC`・`FC_COL_FRAC`・`FC_NODE_ROW_FRAC` | cuts | 0.7・0.9・0.5 | 外す | 変わる | — | 同: 印 0.00〜0.16、根の選びは HiGHS の点数に回る |
| `VBLIFT_PAIRS` | cuts | 10000 | 外す | 変わる | — | 同: 印 0.00 |
| `CUTSEL_PROBE_ROUNDS`・`_WORK`・`_RATIO`・`_TIME_FRAC` | cuts | 6・—・3・0.05 | 外す | 変わる | — | 同: 確かに変わるのは ROUNDS 3〜4 問・WORK 4 問・RATIO 1 問 |
| `NODE_TAB_ROWS` | cuts | 50 | 外す | 変わる | — | 同: 0.02・0.01 |
| `NODE_CUT_MAXLEN_DIV` | cuts | 列 / 40 | 外す | 変わる | — | 同: 0.00 |
| `NODE_CUT_ADAPT_DENSITY` | cuts | 10 × 平均の非零 | 外す | 変わる | — | 同: 印 0.01 (2 問) |
| `HCM_NODE_MAX_CUTS` ほか HCM の 4 つ | cuts | 100 | 外す | 変わる (timtab1 だけ) | — | sweep_cuts.md 1 節: 上限に届いた回 0 |
| `CMIRDELTA_NK`・`_N`・`_QMAX` | cuts | 3・8・64 | 外す | 変わる | — | 同 3.2: 0.00〜0.05 |
| 進みのない停滞の重み 2 (`CUT_STALL_ONE`) | cuts | 2 | M と一緒に見る | 未確認 | — | stage1_FVQq_cuts.md: 種類 w・対象 ?、数えなし (§6 に重ねない) |

**B9 (2) の固定の束 (カット以外)** — §3 の値: `FIXPOINT_RELTOL`→1e-9、木のランダム丸め・`RR_TRIES`、`SHIFTPROP_BACKTRACKS`、`scip_heur_ok`、`DENSE_DENSITY`→疎、`restart_expected`→ROOTRESTART2 の式 (4T だけ)。
`FIXPOINT_RELTOL` (5/3548 回) と木のランダム丸め (外側の成功 7/14785) が最も危なくないので先。`D2B_AGE`・`CUT_AGE_*`・`CUT_MIN_ROUNDS`・`CUT_TIME_FRAC` はカットなので SWEEP-CUTS へ。


### 4.3 カットの行の訂正 (SWEEP-CUTS、2026-12-24 02:44。外した形を直接走らせて分かったもの、上の表より優先)

1. 「変わらない見込み」(A2) から外す: P58 では一度も届かないが、lectsched-5-obj (1T・90 秒) で上限に届く。
   `ROOT_CUT_HIGHS_MAX_CUTS` 1000 → B6 (道筋の変わる束) へ。`MUSHAGG_PAIRS` 3000・`MUSHAGG_ROWS` 200 → 残す (組の数の爆発を止める上限)。
2. 今回は消さない: ROBUST の `WIN`/`FRAC`・`CUTLPCAP_AMIN`・`CUT_LP_WORK_PREV` の「`CMULT` に一本化」。打ち切りの回数は 0 だが、neos-3216931-puriri (150 秒) で上限の 94% まで使い、
   長く走らせれば届きそう。カットの LP の時間の上限で止まった問題もあり、そこでは `AMIN` が働く。
3. 残す: `W_INTSUP`・`W_OBJPAR` (0 にすると 27 問・種 1 の目安で 1.15・1.07)、`VBLIFT_PAIRS` (s250r10 で上限を超える組が多く、外すと組の数が際限なく増える)、
   `CMIRDELTA_N` (格子の次元の上限)、`PATH_AGG_MAX_LEN` (ceil_cuts.md)。
4. 束 A として消した (確かめ中、未 push): `GEN_TOP3_N`・`CUT_CLIQUE_EXTEND_MAX` (カットの側だけ)・`MCF_MAX_CUTS`・`CUTLPCAP_CMULT` (倍率 1 を消し、下限そのものは残る)・`CUT_LP_WORK`・`MPSEP_GATE_K`。
   1T の 97 問で道筋が一致。4T と fuzz は確かめ中。
- 教訓: P58 で一度も届かない上限でも、P58 の外の問題 (lectsched-5-obj・neos-3216931-puriri・s250r10) では届く。A の確かめには P58 の外の重い問題を足すこと (§4.1 の注意と同じ)。

## 5. (4) 残す: 型 (a)・(b)・(c)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `CUT_STALL`・`CUT_ROUNDS`・停滞の伸び幅 1e-4・`STALL_NFRAC` 0.9・`CUT_PHASE2_*`・`CUT_INTOBJ_STALL`・`CUT_STRONG_FRAC` | cuts | 10・25・… | — | — | (a): もう 1 ラウンドの得は回さなかった木と比べないと分からない | README §5 M・cutloop.md: roll3000・neos17・swath1 で向きが逆 (HEAD5 の判断待ち) |
| `PATH_AGG_MAX_LEN` | cuts | 6 | — | — | 定数として最良: 3・12 とも遅い側、問題ごとに分かれない | HEAD5 経由 (ceil_cuts.md の計測): 12 は 1.134 [1.041, 1.235]。sweep_cuts.md 5 節 1 |
| `S4_RINSRATE`・`RRC_MIN_RATE`・`LPFACE_RATE`・`rins_highs:0.1`・`P2RRC`・`locks_heur` | pre | 0.5・0.3・0.3 | — | — | (a): 門の得と損はサブ MIP を回さなかった場合と比べないと見えない | README §5 K・submipgate.md §3〜5: 試作が判断を変えたのは 3 回、1T 1.004 |
| `TREE_RESTART_*` とガード (`RSTFRAC`・`GUARD_ROOT`・`_KFRAC`・`_CROWS`・`_COST`・`_KCUTS`、`tree_restart_due` の 0.05・20・10・0.0005・1.5) | pre | — | — | — | (a): 得は列の縮みでなく再スタートの後の木の速さの変化から | README §5 K2・analysis/rstfrac_20261223: 案が得の rd-rplusc-21 を通さず損の wachplan を通す (8 回中 6 回) |
| `SUBMIP_TIME_MAX`・`_TIME_FRAC`・`NOSOL_CAP`・`SUBMIP_STALL`・`SUBMIP_RENS_*`・`RENS_MAX_DEPTH`・`solve_submip:500` | pre | 6・0.07・250 | — | — | (a)(c): 10teams と h80x6320d を見分けるには回した後の成果が要る | README §5 O・submipcap.md: half/def 1.065・1.056、dbl/def 1.041・1.023 |
| `SB_ITERMULT`・`20/nodes`・`clamp(10, 500)` | lp | 4・20・10〜500 | — | — | (a)(c) | README §5 N・sbiter_n.md: 天井 (一つ抜き) 0.956 [0.891, 1.010]。sweep_lp 4.4: 500 は 0.14〜0.39% |
| `PROBE_EDGE_CAP_MULT`・`CLQPRB_EDGE_MULT` | pre | 10 × 非零 | — | — | (a)(c): 上限は presolve で決まり、組は使われる前に付け替え・重なりの除きを経る | README §5 T・edgecap.md: dbl/def 0.978、mzzv42z は def だけ遅い |
| `PROOF_POOL`・`_IMPORTED`・`_PER_COL` | branch | 2000・500・4 | — | — | (a)(c) | README §5 AC・proofpool.md: 1T half/def 0.987・4T 0.946、得は timtab1 に寄り pk1 は 3 種とも損 (HEAD5 の判断待ち、`_IMPORTED` 単独は未確認) |
| `DOMCOL_MIN_FRAC` | pre | 0.1 | — | — | (d)(a)。外すと害: nu25-pr12 が 1.7〜2.3 倍遅い | README §5 R・domfrac.md: 閾値 0 / 既定 1T 1.016・4T 1.017 |
| `ROOTCAP_*` (`EACH_TL`・`EACH_MIN`・`REM`・`REM_NOINC`・`TOT_TL`・`TOT`・`LATE`) | pre | — | — | — | P58 は (d)、難の問題では (a)(b) | README §5 V・rootcap.md: P58 で枠に届いた回 0/58 |
| `W_INTSUP`・`W_OBJPAR` | cuts | 0.1・0.1 | — | — | (a)(c): 点数の重みで手間は変わらず、選ばなかったカットとの差は反実仮想 | sweep_cuts.md 3.1: 根 0.29/0.37 (31〜32 問) |
| `DEGEN_SHIFT_RUN` | lp | 10 | — | — | (a) | sweep_lp.md 4.4: 10 に届いた回 7.2 万 (41 問)、ずらした得はずらさない場合と比べないと分からない |
| `COST_PERTURB_BASE`・`PERTURB_FACTOR`・`PERTURB_ZERO_COST_FACTOR` | lp | 5e-7・1.0・1.0 | — | — | (a) | 同: 摂動を入れた求解 7.9 万 (58 問)、analysis/lpiter_20261222 |
| `HGS_PLUNGE_NODES`・`nb_plunge_quot`・`nb_sibling_quot`・`HGS_BB_EVERY` | branch | 100・1.0・1.0・10 | — | — | (a): 最良下界のノードの値打ちが数えられない。過去の動的化は不採用 | sweep_branch.md・plunge_20261222。BB_EVERY の k = 1・3・10・30 は区間の内 (treeclose 9.42) |
| `ALNS_CALLS10` | pre | — | — | — | (a) (sweep の見込み) | sweep_pre.md 6 節: 当たり 72% (18 問) |
| `RHBUDGET_*`・FP の値・`DIVE_BACKTRACKS` | pre | — | — | — | (b): 予算切れ 429/559 回で解 0 | README §5 G・heurbudget.md |
| `PRESOLVE_WORK_PROBE0`・`_PROBE`・`CLQPRB_BASE_MULT` | pre | 1.15e9 | — | — | (b): 8 倍でも固定がほぼ 0 | README §5 S・probe0.md (half を測り直す候補は 3 節) |
| `PRESOLVE_WORK_SYM`・`_SYM_LOG`・`SYM_TRIES`・`SYMPRE_PROBE_FRAC`・`SYM_TWIN_GENS`・`SYM_PPLEX_*`・`SYM_SST_*`・`ORBGRP_WORK` | pre | 1.3e8 ほか | — | — | (b)(d)。値でなく、前処理の頭と G_row の検出を機能ごと外す案は別に (省いても 0.9945) | README §5 W・symcap.md: 生成元が変わるのは 2 問、SYM_TRIES で止まった 0 回 |
| `PROBE_EARLY_CANDS`・`PROBE_EARLY_FRAC` | pre | — | — | — | (b): 使われたのは 3 問 | sweep_pre.md 6 節 |
| `IPM_ALPHAS` | pre | — | — | — | (b): 50 回で解 5 | 同 |
| `RR_TRIES_OBJP` | pre | — | — | — | (b): 成功 4% | 同 |
| `ROBUST_FJ_SECS`・`_FEAS_FRAC`・`_FEAS_SECS`・`ROBUST_FJ_MIN` | pre | 6.0・0.5・30.0 | — | — | (b): 4 回とも解なし | 同・queue.md「外したもの」 |
| `NOINC_RENS_*` (LOW 以外)・内点からの丸め・PRECHAIN の窓・クリークの拡張・LIFTSPP の前処理・HNF・ORBPP・`FEAS_FJ_EARLY_FRAC` | pre | — | — | — | (b)(d): P58 で 2〜3 問、成果が 0 か疎い。内点からの丸めは写し違いの直しが先 | queue.md「外したもの」・stage2_HNG2.md |
| `conflict_max_len_of` (`CONFLICT_LEN_INT`・`_LEN_BASE`・`analyze_multi_bumps`) | branch | 0.3 × 整数列 + 100 | — | — | (c): 3 種でそろう 2 問でも節の使われた割合は逆を指す | README §5 A・conflen.md 3・4・4.1 節 |
| `LIT_CONFLICT_POOL`・`LIT_CONFLICT_AGE` | branch | 5000・1000 | — | — | (c): AGEFIT の 4T は種で向きが逆 | README §5 B・confbudget.md 6.4・6.5: 4T 0.905・1.083 |
| `TREE_SEP_RATE`・`_TIME_FRAC`・`_LP_FRAC`・`_PROBE`・`_ROUNDS`・`NODE_CUT_FREQ`・`NODE_CUT_ADAPT_GAIN`・続ける伸び 1.01 | cuts | 0.2・0.1・0.25・10・5 | — | — | (c)。LP_FRAC 0.25 は kasai を守る下限 | README §5 C・treesep.md: 同じ腕が単独で勝ったのは 12 組中 2 組 |
| `SB_LOOKAHEAD`・`SB_MAXCAND`・信頼度の `base_thr`・PLSB | branch | 9・100・1〜5 | — | — | (c): 1T と 4T で向きがそろわない | README §5 D・strongbr.md (PLSB は gxu → 0 に変えた) |
| `CUTSEL_MAXPAR`・`CUTSEL_GOODMAXPAR`・`CUTSEL_MIN_REL`・`CUT_WIDE_*` | cuts | 0.3・—・0.5 | — | — | (c): 得損の向きが種で入れ替わる | README §5 F・cutcount.md: 0.997〜1.046 |
| `LNS_CALL_MIN`・`LNS_CALL_MULT`・`LNS_FREQ` | pre | 0.3 | — | — | (c) | README §5 I・lnscall.md: 種 2 で同じ腕が最良なのは 2 問 (偶然の期待 2 問) |
| `OBJPROBE_GAP`・`P_STREAK`・`OBJPROBE_GIVEUP`・`OBJPROBE_EVERY`・`_TIME_FRAC`・`_CALL_SECS`・`_MAX_COLS`・`ROOT_OBJ_PROBE_MAX_GAP` | pre | 0.1・3・… | — | — | (c): p の 1 回の手間 ~1e-5 秒、損得は根の道筋の変化 | README §5 J・objprobe.md |
| `LU_MAX_UPD`・`FT_*` (U の群) | lp | 64 | — | — | (c): 最良の腕が def 15・dyn 15・dbl 8・half 7 | README §5 U・lpspeed.md 4.2: dyn/def 0.975、P58 の解けた数 50→48 |
| `SB_QUOT`・切片 25000 | branch | 0.125 | — | — | (c): 成果 ÷ 手間と dbl/def の順位相関 −0.11 | README §5 X・sbquot.md: そろうのは 22 対中 8 (偶然 7.3) |
| `CONFLICT_LEVELS` | branch | 5 | — | — | 下げる側は (c)、上げる側は (d) だが外すと nw04 13 → 45 秒 | README §5 AA・conflevels.md |
| `S3PROP_CONT_FRAC` | branch | 0.3 | — | — | (c): timtab1 は種で向きが変わる | README §5 AB・s3prop.md: half/def 1.010・dbl/def 0.976 |
| `POOL_CUTS_PER_NODE`・`POOL_ROUNDS` | cuts | 10・2 | — | — | (c): 種 3 で向きが逆 | README §5 AD・poolcuts.md: half 0.938・0.932・1.057 |
| `CUTSEL_HIGHS_MAXPAR` | cuts | 0.5 | — | — | (c): 種の向きがそろわない | highsmaxpar.md 0 節: half 0.970・0.998・1.020 (HEAD5 の判断待ち) |
| `CMIR_NDELTA`・`CMIR_NDIV`・CMIR の δ の候補 | cuts | — | — | — | (c): 手間比 0.96〜1.00 は値を変えない影と同じ | sweep_cuts.md 3.1: 0.11〜0.15 |
| `GEN_TOP3_N` | cuts | 3 | — | — | (c)(d): 2 倍では 1 回も変わらない | 同: half 9 問 |
| `WPROD` の偏り | branch | 0.2 | — | — | (c): 最も広く変わるが時間は中立 | sweep_branch.md・candp_20261203: 1.001・0.989 |
| `XB_CHECK_CADENCE` | lp | 20 | — | — | (c): 天井 0.3% | sweep_lp.md 4.4: 再分解 0.4% |
| `REUSE_MAX_BACKOFF`・`_SHIFT_CAP` | lp | 16・5 | — | — | (c): 既に成否で動的 | 同: 見送り 3482 回 (39 問) |
| `R_SPARSE_MIN_ETAS`・`DENSE_INPUT_FRACTION`・`BORDER_*` | lp | — | — | — | (c): 分解は全体の 0.75% で天井が低い | 同 |


### 5.5 (5) 残す: 数値・停止・記憶の安全 (49 行)

| 値 | 領域 | 今の値 | 外した形 | 道筋が変わるか | 残す理由 | 根拠の記録 |
|---|---|---|---|---|---|---|
| `FEASTOL` (domain.rs:12、mcf.rs:54) | branch | 1e-6 | — | — | 許容誤差 | src の grep |
| `HUGE_ACT` (domain.rs:3273) | branch | 1e15 | — | — | 大きい活動量の扱い | 同 |
| `ACT_CANCEL_TOL` (domain.rs:3286) | branch | 1e-3 × FEASTOL | — | — | 打ち消しの許容 | 同 |
| `PATHH_FEASTOL` (separation.rs:12387) | cuts | 1e-6 | — | — | 許容 | 同 |
| `LPINF_EPS`・`TINY_WIDTH_TOL` | branch・pre | FEASTOL | — | — | 許容 | 同 |
| 1e-9 の丸め・比べ (cuts.rs `TOL`/`EPS`・lassoagg.rs `TOL`・symdyn.rs `EPS`) | cuts | 1e-9 | — | — | 許容 | 同 |
| `PROOF_NUM_TOL` | cuts | 1e-9 | — | — | tol | stage1_FVQq_cuts.md |
| `CUTSEL_PROBE_MIN_GAIN` | cuts | 1e-6 × 根の LP | — | — | tol | 同 |
| `CUT_SMALL_REL`・`CUT_SMALL_FLOOR` | cuts | 1e-4・1e-3 | — | — | tol | 同 |
| `finish_cut` の係数の幅 | cuts | 1e6 | — | — | safe (数値の悪いカットを捨てる) | 同 |
| `TAB_MEMCAP` | cuts | 1 億非零 | — | — | OOM の安全網 | 同 (hang_20261129) |
| `ZH_MAXWORDS` | cuts | 5e7 | — | — | 記憶 | 同 |
| `CMIRDELTA_SECS` | cuts | 20 秒 | — | — | 時間の安全網 | 同 |
| `CUT_POOL_NNZ_MULT` | cuts | 20 × 非零 | — | — | 記憶 | 同 |
| `CUTLPCAP_CMULT` | cuts | — | — | — | 根のカットの LP の上限として 1 つだけ残す (P58 では 1 回も変わらない) | sweep_cuts.md 3.2、§3 |
| `select_branch_inner` の同点の幅 | branch | 1e-6 | — | — | tol | stage1_FVQq_branch.md |
| `MEM1_SIBLU`・`_ROWS` | branch | 1・1000 | — | — | 記憶 | 同 |
| `INTNODE_BRANCH` | branch | 1 | — | — | 正しさ | 同 |
| `reset_to_root:64`・`CUTPOOL_PROP_REFRESH` | branch | 64・512 | — | — | 活動量の誤差の計算し直し | stage1_FVQq_prop_lcg.md |
| `analyze_conflict:10_000` | branch | 10000 | — | — | 歩数の安全網 | 同 |
| `CONFLICT_INT_TOL`・`CONFLICT_CONT_TOL` | branch | — | — | — | tol | 同 |
| `LitConflictPool` の作り直しの大きさ・`push_pool_row` の非零の上限 | branch | — | — | — | 記憶 | 同 |
| `solve_under:64`・`255`・`TCLK_N`・`Handle:500µs` | branch | — | — | — | 期限を見る間隔・欄の数 | 同 |
| `strengthen:2^26`・`DL_CHUNK` | branch | — | — | — | tol・期限 | 同 |
| `SYM_OF_ORBIT_MEM_MB`・`_SCHREIER_*` | branch | 256 MB ほか | — | — | 記憶 | 同 |
| `run:cap*10`・`ext_check` 32 反復・`DL_SLOW` | lp | — | — | — | 壁時計の安全網・期限 | stage1_FVQq_lp.md |
| `PRIMAL_REPAIR_LIMIT`・`PRIMAL_BLOWUP_RATIO`・`PRIMAL_P1_CYCLES`・`HANDOFF_MAX_ROUNDS` | lp | 8・1e6・200・3 | — | — | safe | 同 |
| 単体法の許容誤差の群 (`TOL`・`PRIMAL_FEAS_TOL`・`HARRIS_RATIO_TOL` ほか約 35) | lp | 1e-14〜1.0 | — | — | tol | 同 |
| 単体法の安全の上限の群 (`MAX_ITERS_*`・`UNCERTIFIED_MAX`・`ROLLBACK_MAX` ほか) | lp | — | — | — | safe | 同 |
| `STABILITY`・`LI_PIV_REL*`・`XB_DRIFT_ESCALATION_STEP` | lp | — | — | — | 許容・安全 | sweep_lp.md 4.4 末尾 |
| 停滞・巡回の上限 (`STALL_LIMIT_*`・`GREATEST_IMPROVEMENT_*`・`INFEASIBLE_PLATEAU_*`・`PLATEAU_OBJ_REL`・`DISCARD_CYCLE_LIMIT`・`H2_TROUBLE`・`PRIMAL_STALL_*`・`_FROZEN_ITERS`・`_NO_IMPROVE_ITERS`・`_RISE_LIMIT`・`RESIDUAL_CHECK_MULTIPLIER`・`FT_CHECK_INTERVAL`) | lp | — | — | — | 停止を保証する安全網。P58 で 1 回も発火しない (型 d) が消さない | sweep_lp.md 4.3 |
| `IPM_MAX_ITERS`・内点法・クロスオーバーの許容と安全の群 | lp | — | — | — | tol・safe | stage1_FVQq_lp.md |
| `CAL_BUILD_*_COEF`・`IPM_TICKS_PER_FLOP` | lp | 34・100・3・0.03 | — | — | 手間の時計の定義 (動かすと 1T の決定性の物差しが変わる) | 同 |
| `UNB_FEAS_SECS` | pre | 60 | — | — | safe | stage1_HNG2.md |
| `SYM_TIME`・`ORBGRP_MEM`・`ORBGRP_MAXS`・`HO6_SYMREFINE_ITERS` | pre | — | — | — | safe (sweep_pre でも ORBGRP は 1 問) | 同 |
| `CLQPRB_EDGE_MAX`・`CLQPRB_TIME` | pre | 6e6・6 秒 | — | — | safe | 同 |
| `PROBE_TIME`・`_TIME_FOUND`・`PROBE_ADAPT_WORK`・`_ADAPT_TIME`・`_ADAPT_TIME0` | pre | — | — | — | safe | 同 |
| `PRESOLVE_WORK_SAFE`・`PRESOLVE_WORK_LP_SECS` | pre | 10・30 秒 | — | — | safe (LP_SECS は既定で通らない LP の固定の中、A1 と一緒に消せる) | 同 |
| `PROBE_EQUIV2_TIME`・`_GIVEUP_TIME` | pre | 0.5・0.1 秒 | — | — | safe。EQUIV2 は既定で通らないので A1 と一緒に消せる | 同 |
| `EMPTY_ROW_FEAS_TOL`・`CS_OBJ_PIVOT_RATIO` | pre | 1e-7・1e-6 | — | — | tol | 同 |
| `POSTSOLVE_REPAIR_SECS` | pre | 2 秒 | — | — | safe | 同 |
| 記憶の見張り `MEM2_FRAC`・`MEMCAP_*` (6 件) | — | — | — | — | 記憶 | stage1_HNG2.md 冒頭 (分担外) |
| `HNFPRE_WORK`・`HNFPRE_SECS` | pre | — | — | — | 安全網 (一度も届かない) | sweep_pre.md 6 節 |
| `PROBE_TIME_SUB` | pre | — | — | — | 安全網 | 同 |
| `GAP1_TIME` | pre | — | — | — | 安全網 | 同 |
| `IPM_TIME` | pre | — | — | — | 安全網 | 同 |
| `SUBFIX_ITERS` | pre | — | — | — | 安全網 | 同 |
| `WC_SHIFTPROP`・伝播の手間の上限 `work_cap:20×非零+1e6` | pre | — | — | — | 安全網 (§3 で SHIFTPROP の唯一の上限にする) | 同 |
| `DOMCOL_PAIRS`・`DOMCOL_PRED`・`DOMCOL_REV` | pre | — | — | — | 外すと nw04 の組が 4.9 億になり 18 秒 → 30 秒で終わらない | sweep_pre.md 3 節 |

## 6. 根拠の記録がなかった値 (30 行、2026-12-24 に数えて外した形も走らせた)

数え・腕・束の記録は `analysis/removeC_20261224/README.md`。判断は (a) 外しても道筋が同じ → 消す、(b) 道筋が変わるが悪くない → 束で比べる、(c) 残す。
束 `b6`・`b7` は `ENOMOTO_MIP_NOCONST` の札で、2026-12-25 に 20 個を既定で入れた (残したのは `lmrow`・`sf16`・`spawn`)。比は `b6` が 1T 0.992 [0.947, 1.040] (手間)・4T 1.004 [0.986, 1.022] (秒)、`b7` が 4T 0.998 [0.978, 1.018]。**4T の秒は DYNCOUNT=1 付きで測っていたので判断に使わない** (removeC_20261224 の README 4.4 節。付けずに測り直した P58・300 秒・種 3・4 の (秒 + 10) の比は、1T の `b6` 0.996 [0.955, 1.038]、4T の `b6`+`b7` 0.986 [0.959, 1.013]。同 4.7 節)。既定にするかは未定。
「手間」は 1T の tick の合計の比 (外した形 ÷ 既定、300 秒・種 1、かっこは問題数)。「回」は P58 種 1 の判定の回数 (主 + サブ MIP)。

| 値 | 今の値 | 数え | 外した形の結果 | 判断 |
|---|---|---|---|---|
| `PRESOLVE_EXTRA_ROUNDS_LARGE`・`PROPAGATION_PASSES_LARGE` | 20・20 | 当たり 0/176 + 0/4366 (既定の不動点モードでは通らない) | P58 の 48 問で一致 | **(a) 消した** |
| `RSTCRIT_NNZ` | 0.05 | 39 回中 22 回止める (16 問) | 8 問では同じ、全問では swath1 が変わる (0.93) | (b) 束 `b6` |
| `root_reduced_cost_inner:10` (`RRC_LURK`) | 1/10 | 50 回中 37 回止める (32 問) | 8 問では同じ、全問では 4 問が変わる (手間はほぼ同じ) | (b) 束 `b6` |
| `TWOOPT_CANDS` | 256 | 7 問 | 9 問では同じ、全問では blp-ar98 が変わる | (b) 束 `b6` |
| `MAX_RESTARTS` | 4 | 1T は 0/1634、4T は 9/1656 (2 問) | 1T は同じ | (b) 束 `b6` |
| `CUT_PHASE2_MAXPAR` | 0.3 | 2 問 | 0.955 (4) | (b) 束 `b6` |
| `fj2_search_from:1024` (`FJ_TOTAL`) | 1024 | 14 + 13 問 | 1.002 (9) | (b) 束 `b6` |
| `LOCALMIP_SAMPLE_ROWS` | 3 | 20 問 | 1.000 (9)、blend2 (1T、32 種) 1.31 で 4 本が 7.7〜15 倍 | (c) 外すと悪い: 前処理の FJ + Local-MIP が解を見つけられず上限まで回る (removeC_20261224 の 4.8 節。札 `lmrow` は `b6` から外した) |
| `LOCALMIP_SP`・`_CHAIN_DEPTH` | 3e-4・32 | 6・19 問 | 1.001 (7)・0.997 (9) | (b) 束 `b6` |
| `subfix_dive_with` の列の選び (`SFCH`) 0.5・幅 0.1・16 列ごと | 0.5・0.1・16 | 7・36 問 | 0.947 (4)・1.000 (9)・1.006 (9) | (b) 束 `b6`。16 列ごとの `sf16` は束から外して残した (removeC_20261224 の 4.14・4.15 節) |
| `OUTCOME_MIN_NODES` (6.1 から) | 50 | 1530 回中 882 回変わる (33 問) | 0.903 (9) | (c) 外すと悪い: nw04 が種 3・4 とも 1.5 倍 |
| `interior_rounding:α` | 1.0〜0.2 の 5 点 | 40 問 | 1.0 だけにして 0.943 (7) | (b) 束 `b6` |
| `BB_EVERY_INC` | 4 | 39 + 39 問 | 暫定解のない側と同じ 10 にして 1.024 (7) | (c) 外しても得がない (悪い問題の側で 1.013) |
| `select_branch_inner:20` | 20 | 988433 回中 31345、サブは大半 | 1.003 (7) | (c) 外すと悪い: roll3000 が種 3・4 で 2.1・1.6 倍 |
| `LNS_TIME_MIN` | 0.02 | 毎回 | 0.924 (9) | (b) 束 `b6` |
| `OBJPROBE_RR_TRIES` | 2 | 50 問 | 1 にして 0.985 (7) | (c) 外すと悪い: qiu が種 3・4 で 1.6・1.4 倍 |
| `HEUR_MU_HYST`・`_STAGNANT`・`_MIN_OBS`・`_ROLE_MIN_OBS` (4T) | 0.5・4・3・10 | 判断が変わる 22/207・254/1437・0/1437・67/1437 | 1・1・1・1 | (b) 束 `b7` |
| `HEUR_ROLE_PATIENCE` (4T) | 20 | 当たり 1/197 | 上限なし | (b) 束 `b7` |
| `HEUR_TRIG_WARM_FRAC`・`HEUR_TRIG_NODES` (4T) | 0.05・100 | 1735・1912 回 / 1982 | 0・0 | (b) 束 `b7` |
| `TREE_SPAWN_NODES`・`TREE_HEUR_DIV_NOINC` (4T) | 2・2 | 49/106、DIV は P58 で通らない | 1・1 | DIV は (b) 束 `b7` (札 `hdiv`)。SPAWN は (c) 外すと根の強分枝をスレッドで分けられない (札 `spawn`、removeC_20261224 の 4.14 節) |
| `CLIQUE_SIG_A`・`_SIG_B` | 1.8・0.41 | 53 問 | A = 0 で 0.981 (8)、B = −1000 で同じ (8) | 上限に当たる 41 問で比べた (removeC_20261224 の 4.22 節)。B = −1000 は重いほうに寄るので採らない。A = 0 (いつも 50 本) は 1.009 [0.927, 1.097] で外す候補。4T と秒は未確認で、既定は変えていない |
| `SUBFIX_RATE0` | 0.6 | 35 問 | 0.95 で 0.962、0.3 で 0.986 (9) | (c) 出発の値。その後は成果で動く。半分・2 倍で差がない |
| `NOINC_RENS_RATE` | 0.8 | 3 問 | 0.4・0.95 とも swath1・physiciansched6-2・ns1116954 の秒は大差なし | (c) 目標の固定率そのもので、外した形がない |
| `rens_hs:0.5` (やり直しの倍率)・SUBFIX の幅の半減 0.5 | 0.5・0.5 | 3 問・1 問 | 0.8 で 1.005 (4)、0.25 で同じ (4) | (c) 倍々に下げる段の比。外した形がない |
| `rens_hs:0.1`・`RENS_RATE`・`PROOF_BB_EVERY` | 0.1・0.6・1 | 既定では通らない (試作の中) | — | 試作 (`TREERENS`・`SUBA_RATE`・`PROOF_SWITCH`) を消すときに一緒に消す |
| `hnf_presolve:3` | 3 | 1T 0/88、4T 0/100 | 1T は同じ | (c) 停止の安全: 1 巡ごとに前処理を丸ごとかけ直し、期限を見る所がない。範囲の広い整数列で巡りうる (`FIXMORE_ROUNDS` と同じ) |
| `MAX_FILLIN` | — | 4 + 5 問 | 1.195 (6) | (c) 外すと悪い (h80x6320d 1.37・roll3000 1.44・neos17 1.43) |
| `LOCALMIP_SAMPLE_COLS` | 64 | 16 問 | 1.354 (9) | (c) 外すと悪い (exp-1-500-5-5 2.99・nu25-pr12 2.36) |
| `LMIP_SWAP` | — | 5 問 | 1.197 (5) | (c) 外すと悪い (physiciansched6-2 1.84) |
| `run:2.0` (6.1 から) | 2.0 | 310 回中 265 (27 問) | 上限なしは 6 問が 300 秒で解けない。1 倍 0.974・4 倍 1.006 (8) | (c) 停止の安全。値には鈍い |
| `fj2_search_from:256` (`FJ_SINCE`) | 256 | 57 + 13 問 | 1.001 (7) だが neos-827175 1.60・mc11 0.62 | (c) 停滞で止める役 |
| `local_search_heur:200×非零` | 200 | 当たらない | 1T は同じ | (c) 停止の安全 (手間の上限) |
| `OBJPROBE_RR_WORK` | 200 | 3 問 | 同じ (7) | (c) 停止の安全 (手間の上限) |
| `IPM_PUSH_ITERS`・`_PUSH_STALL` | 15・2 | — | 同じ (7・7) | (c) 停止の安全 |
| `IPM_PUSH` | 1e-3 | 41 問 | 1.000 (7) | (c) 数値の精度。第 43〜46 回の比較で決めた (docs/crossover.md) |
| `GONDZIO_BIG_*` | 5e10・500・2 | 当たり 0/44 | P58 に届く問題がない | (c) neos-3025225 で 44 → 30 反復 (boxed.rs) |
| `FJ_MIX_SLICE`・`_LEAD` | —・0.75 | 1T の LEAD は判断が変わらない、4T は 236/615 | SLICE 0.4 で同じ (7) | (c) スレッドの分け方。先導の入れ替わり自体は成果で動く |
| `LNS_TIME_FRAC` | 0.08 | 毎回 | 1T は暫定解の後は `alns_budget_frac` に置き換わり、同じ (7) | (c) 1T では P58 に効かない。4T と暫定解のない間は使うので消せない |
| `HEUR_MU_PRIMAL`・`_KAPPA` (4T) | 0.002・1.0 | 107・310 / 1437 | — | (c) 役を替える判断の基準そのもの。KAPPA 1 は釣り合いの点 |
| `HEUR_ROLE_MIN_THREADS`・`_COOLDOWN` (4T) | 4・5.0 | 冷却 14 回 (10 問) | — | (c) 前者は 4T で常に真。後者は倍々に延ばす待ちの初項 (0 だと延びない) |
| `LMBOOST_*` (4T) | 10・0.1・… | P58 では 0 問で発動 | — | (c) comp07-2idx を直す根拠がある (comp07_20261111.md)。P58 では決められない |
| `FEAS_EARLY_LMIP_THREADS`・`_SLICE` | 1/4・0.2 | 数えていない (印を置き忘れた) | SLICE 0.1・0.4・1.6 は ns1116954・physiciansched6-2 で目安の秒だけ | (c) 4 分の 1 は根拠の記録があった (feas_early_lmip_20261102.md: ns1116954 が 2 + 2 で 58 秒、3 + 1 で 6 秒)。SLICE は 1T の交互の刻みで、外した形がない |
| `take_used_unshared:1` (4T) | 1 | 毎回 | 0 回は「使われた」の定義に反する | (c) 最小の回数で、外した形がない |
| LCGBANK・LCGTHREAD `e`・`LCGTCLK` `a`・LINLEARN | — | — | — | (c) 調整の数はなく、倍々・1/2 の事前だけの成果型。LINLEARN は時刻を読む間隔 |
| `RHBUDGET_OFS` の裸の 2 | — | — | — | 値がない: stage1_HNG2.md の「RHBUDGET_OFS 2」は値の個数で、裸の 2 という定数はない |
| `LARGE_PRESOLVE_MIN_ROWS` | 10000 | 5 + 2 問 | — | (c) Netlib で退行した記録がある (params.rs の `INEQ_SINGLETON_LARGE`) |
| `SPLIT_G` | — | — | 0.936 (7) | (c) 表現の切り替えで、調整の値でない |
| `PRESOLVE_REL_TOL` | — | — | — | (5) 数値の安全 (ken-18 の誤判定) |

### 6.1 未分類 (1 行)

| 値 | 状態 |
|---|---|
| 内点法・クロスオーバーの値 (`XO_*`・`DUAL_TIME_FACTOR`・`REFACTOR_WORK_FACTOR`・`MAX_BORDER`・`LI_*`・`MEGIDDO_*`) | 判断できない: 根の LP の重い別の組が要る。「P58 1T で内点法は 0 回」の記録は古く、今は中心の点の丸めで 43 問で呼ばれる |

`run:2.0` と `OUTCOME_MIN_NODES` は 6 節へ移した。

## 7. 記録の食い違い (新しい記録を採った)

| 値 | 古い記録 | 新しい記録 (採った) |
|---|---|---|
| `POOL_CUTS_PER_NODE` の当たり | dc2 (queue.md): 上限に届いた 6.3% | CONFLEVELS の直接の数え (poolcuts.md): 23/30 問・ラウンドの 35%。dc2 は LP の行数の増えで判定した数え落とし |
| `CONFLICT_LEVELS` | dc2: 止めた解析 69.2% | conflevels.md: 5 段目以降で節の出ない段に来た割合で、捨てた節の割合ではない |
| `SB_QUOT` の当たり | dc.md: 19/34 | dc.md の訂正・sbquot.md 1 節: 17/38 問 (先端)。19/34 は大幅な過少。`MAXCAND` 7/34 も過少の恐れ |
| `SB_LOOKAHEAD` | dc.md: 0/34 = 当たらない | dc.md の訂正 (Ewwj): PLSB が入ると `sb_stop_other` に入る数えの誤り。4.5 で 11 問中 5 問の道筋が変わる |
| `S3PROP_CONT_FRAC` の kakapo | stage1_FVQq_prop_lcg.md: kakapo が良くなる | s3prop.md 末尾: bigm_20261209 では kakapo は解・下界が同じでノードの速さが 0.50 倍 |
| `ROOT_MAX_CUTS` の当たり | dc.md の表: 40/53 ラウンド | dc.md の F の訂正: 上限 50 に届いたのは h80x6320d・mc11・30n20b8・bnatt500 の一部だけ |
| `ROOT_OBJ_PROBE` | stage2_HNG2_root.md 束 11: 61 回中 20 回 | dc.md の J の訂正: P58 で一度も走らない (`MIN_CANDS` 500)。sweep_pre でも 66 問 skipped |
| `ramphcs` (σ ≥ 0.5) | sweep_branch.md の初めの表: 12/23 問で変わる | 同 (2026-12-23 訂正): 既定で判断を変えない → A1 |
| `CW_RAMP_*`・`DEGEN_BRANCH`・`LIT_EXPLAIN_BUDGET` | queue.md: 「既に成果で動くもの」で外した | sweep_branch.md: 中の定数は判断を変えていた → (1)・B5 |
| `CW_RAMP_MID` | sweep_branch.md・queue.md 19: 残す候補 4 位 | Eug の計測 (HEAD5 経由): 0.345・1.38 とも 約 0.96 で区間が 1 をまたぐ → B5 (なくせるか試す) |
| `PATH_AGG_MAX_LEN` | sweep_cuts.md・queue.md 11: 残す候補 1 位 (成果型) | ceil_cuts の計測 (HEAD5 経由): 両側とも遅い → (4) 残す |
| `NODE_CUT_MAXLEN_MIN` | sweep_cuts.md・queue.md 12: 残す候補 2 位 (成果型) | 同: 0.998・1.009、天井 0.964 [0.896, 1.026] → B6 (なくせるか試す) |
| LCG の `POOL_CAP` | queue.md: 成果で消す試作 LCGX `c` が既にある | sweep_branch.md: 2 倍で変わる回がほぼない → B2 |
| `CUT_AGE_*` | stage2.md #6: ROWKEEP `t` で置き換える (△) | queue.md: 既定の ROWKEEP の本体の木では使わず、サブ MIP など → §3 |
| `CLIQUE_EXTEND_MAX` | sweep_cuts.md: 根 14 問で 0 | sweep_pre.md: 前処理の主 2 問で変わる。使い場所が 2 つとみてカット側 A2・前処理側 B3 |
| `run:2.0` | queue.md: I で扱い済み | sweep_pre.md 5 節: 数えていない → 未分類 |
| SWEEP-CUTS の初めの数え | — | sweep_cuts.md 2 節: `ticks::snap`/`restore` が DIAG を戻さず道筋を変えていた。直す前の数えは捨てた (採ったのは直した後) |

## 8. 試作に回す順

更新 (2026-12-24 02:40): G4 の残り `DEGEN_BRANCH` の真ん中 0.8・`HY_DYNW_MULT` 1 も Ei45 の天井 (brceil、d6d32be1e6) で揺れとして閉じた (0.968〜0.996)。G4 は成果型の群として残らず、どれも B5 (なくせるか試す) へ。

更新 (2026-12-24 00:30): G4 のうち `est_of` の重み 0.5 と LCG の活動度の減衰 0.95 は SWEEP-BRANCH が天井を測って閉じた (両向きで同じくらい速い揺れ、sweep_branch_ceil.md)。成果型にせず、なくせるか試す側 (B5) に移す。`CW_RAMP_MID` も同じ (Eug)。

担当の割り当て (HEAD5、2026-12-24): A1・A2 のカット以外は SBQUOT、カットの分 (A のカットと B6) は SWEEP-CUTS、B5 は SWEEP-BRANCH、B1〜B4・B9 は A が入った後に空いた 5.6 の子へ。`CUT_AGE_*` → ROWKEEP は推論なので B6 の中で確かめる。`D2B_AGE` は GGo5 のまとめを待つ。済んだら担当の欄を更新する。

確かめ: A は check_default・P58 の早く解ける問題のノード数の一致・fuzz 1T/4T。B は印つきで P58 1T・4T × 種 1〜3、1.00 付近以下 (README §4)、遅ければ半分に割る。
成果型は README §4 の段 3 の形 (half・def・dbl と試作の腕、問題ごとの天井)。どれも HEAD5 の返事の後で、ここでは実行しない。カットの値の束 (B6 と (2) のカットの行) は SWEEP-CUTS が別に作る。

| 順 | 束・群 | 中身 | 型 | 確かめ | 見込みの手間 | 担当 (HEAD5、2026-12-24) |
|--:|---|---|---|---|---|---|
| 1 | A1 (カット以外) | 既定で通らない LP・前処理・分枝の値 38 行 (枝ごと消す) | A | check_default・P58 早く解ける 34〜41 問のノード数一致・fuzz | 小 (削り + 計測 1 回) | SBQUOT |
| 2 | A2 (カット以外) | 一度も効かない・隠れる 23 行 (`LIFTSPP_GROW`・`PARALLEL_KEPT_TRIES`・`CONFLICT_TIME_FRAC`・`PLUNGE_DEPTH_MAX` ほか) | A | 同 + P58 外の重い問題 数問の 1T ノード数一致 | 小 | SBQUOT |
| 3 | B9 前半 | `FIXPOINT_RELTOL`→1e-9、木のランダム丸め (外側は回さない・サブ MIP は予算なし)・`RR_TRIES` | B | P58 1T・4T 種 1〜3 | 中 | A の後に空いた子 (5.6) |
| 4 | B1 LP | `FT_MAX_UPDATES`・ノードの LP の 2 つの上限・`CHUZC1_*`・行数の境など 9 | B | 同 | 中 | 同 |
| 5 | B2 伝播・衝突 | `DOMAIN_PROP_WORK_MULT`・`CONFLICT_WORK`・`CUTPOOL_PROP_*`・`RCSTRONG_*`・LCG `POOL_CAP` など 10 | B | 同 | 中 | 同 |
| 6 | B3 前処理 | STRIKES の 3 つ (1T 種 1 で 1.000 済み)・`CLQ_ROW_*`・`FORCEQ_MAXLEN`・`PRR_MIN_ROW_FRAC` など 11 | B | 同 | 中 | 同 |
| 7 | B4 解探し | `S3GAP`・`WC_*`・`RENS_*`・`SUBFIX_*`・FP など 11 | B | 同 + noinc の暫定解の出にくい 9 問 | 中 | 同 |
| 8 | B9 後半 | `SHIFTPROP_BACKTRACKS`→手間の上限、`scip_heur_ok`→暫定解なしのときだけ、`DENSE_DENSITY`→疎、`restart_expected`→ROOTRESTART2 の式 (4T) | B | 同 | 中 | 同 |
| 9 | B5 分枝の定数 | `CW_RAMP_MID` と ramp の 4 つ・衝突の増し・`MINREL`・床・`HY_*_W`・SB_ADAPT の値・`GR_AUTO_MIN_FRAC` など 14 | B | 同 (変わる回が数 % あるので B の最後) | 中〜大 | SWEEP-BRANCH |
| 10 | G1 | LP の道の切り替え | **済み (2026-12-24)**。15 値 → 5 値、残りのうち 3 値は束 B1 へ | sweep_lp.md 8 節 | — | — |
| 11 | G4 (P2) | `DEGEN_BRANCH` 0.8・`est_of` 0.5・`HY_DYNW_MULT`・LCG の減衰・`LIT_EXPLAIN_BUDGET` (予算なしを先に) | 成果型 | brceil_20261223 の天井の後 | 大 | Ei45 (brceil、天井を計測中) |
| 12 | G2 (P2) | `EXT_CUTOFF_EVERY` (推定と正しい検査の食い違いを先に数える)・`PIVOT_SEARCH_LIMIT`・`REBUILD_FILL_LIMIT` (REUSE の後退に含める) | 成果型 | sweep_lp.md 6 節の見立て → 試作 | 大 | 未定 |
| 13 | G5 (P2) | `RRC_RATE` (`subfix_target`)・`PROBE_PASS_FRAC`・`GAP1_PROBE_ITERMULT`・`OBJPROBE_RR_*`・`SUBMIP_NODES_*` (OUTCOME)・`PRE1T_FJ` (STAGEEFF) | 成果型 | 半分・2 倍の腕で分かれるかを先に (型 (c) なら閉じる) | 大 | 未定 |
| 14 | §6 | 根拠のない 30 行を数える (4T だけの値は 4T 60 秒) | 数え | DYNCOUNT の印、check_default と P58 の `=0` との比べ | 中 | 未定 |
| 15 | G6 (P2) | 4T の同期・共有の間隔、Luby | 成果型 | 4T だけ。方針 (1T と 4T で揺れる設定は既定にしない) により最後 | 大 | 未定 |
| (別) | カットの束 | A1・A2 のカットの行、B6 (20 行)、(2) のカットの行 (`D2B_AGE`・`CUT_AGE_*`・`CUT_MIN_ROUNDS`・`CUT_TIME_FRAC`・`CUT_LP_WORK` 群)、G3 | A・B・成果型 | SWEEP-CUTS が束を作る | — | SWEEP-CUTS |
