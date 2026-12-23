# subrootcmp: 根の sub-MIP を HiGHS と比べる (2026-12-21、HEAD5 経由の利用者の依頼)

依頼: gapsplit (analysis/gapsplit_20261221) で「HiGHS が根の sub-MIP (ログの Src `L`) で最適値を見つけ、当方は見つけられない」問題について、
根の sub-MIP (RENS・RINS など) の差を突き止める。そのうえで、当方の sub-MIP の要素を診断用の印で 1 つずつ変え、最適値に届くまでの時刻が
どれだけ縮むかを 5〜10 問で測る。まず調べ、試作は結果を見てからにする。

## 0. 結論

- **差は sub-MIP を解く力にあり、固定の選び方の差ではない**。当方の根の sub-MIP を書き出し、当方の固定のまま HiGHS で解く。
  呼んだ時点で当方がまだ最適値を持っていなかった 70 本のうち、
  - HiGHS の `solveSubMip` の設定で解くと、6 問 (11 本) で最適値に届く。
  - 当方の sub-MIP の形では 0 本。
  - 当方を外側の求解として 30 秒解いても、4 問 (4 本) にとどまる。
- **HiGHS の sub-MIP の中で効くものは 1 つではない** (段 C、4 問)。
  - qnet1・h80x6320d: 発見法を全部切っても、sub-MIP の根 (前処理・カット・LP) で届く。
  - neos-1171448: 発見法の手間 0.8 と、入れ子の RENS・RINS が要る。どれを欠いても届かない。
  - mushroom-best: ノード上限を外すと届く。
- **当方の印を 1 つずつ変えても、ほぼ縮まない** (段 B、8 問)。変えた印は、成果連動の打ち切り・ノード上限 ×10・解なし/停滞の打ち切り・
  強分枝・HiGHS 風の全部・SUBOUTER。
  - はっきり縮んだのは SUBOUTER (外側の形で解く) の neos-1171448 (42 → 23 秒) と turia (422 → 331 秒) だけ。
  - ノード上限・打ち切りの規則・固定の割合の 1 か所を HiGHS に合わせる直しでは、差は埋まらない。
- **伸びしろの見積もり** (`est_a.md`): 当方の根の sub-MIP が HiGHS の設定と同じ結果を出したとして計算した。
  - 大きく縮むのは neos-4413714-turia (422 → 46 秒) と neos-933966 (143 → 43 秒) の 2 問。
  - ほかの 4 問はほぼ縮まない。当方が根の sub-MIP を呼ぶ時刻 (12〜28 秒) が、もう HiGHS が最適値を見つける時刻に近いか遅い。
- gapsplit の「HiGHS が根の sub-MIP で見つける」25 問の内訳 (段 A の 21 問):
  - 7 問: 当方は根の sub-MIP を呼ぶ前に、もう最適値を持っていた。p200x1188c・neos-2978193-inde・neos-3381206-awhea・neos-860300・
    exp-1-500-5-5・dano3_3 と、ほぼ同じ時刻に届く neos5。遅れは sub-MIP 以外 (根までの時間・証明)。
  - 6 問: 当方の固定のままで HiGHS の sub-MIP なら届く。qnet1・neos-1171448・h80x6320d・mushroom-best・neos-933966・turia。
  - 8 問: 当方の固定ではどちらも届かない。neos17・physiciansched6-2・dano3_5・satellites2-60-fs・neos-848589・
    nursesched-medium-hint03・uccase9・bab2。HiGHS は自分の根の LP (と再スタートの後) から作る別の固定で見つける。
    うち 4 問 (848589・nursesched・uccase9・bab2) は、HiGHS も根で 300〜400 秒かけている。
- 次の一手の案は 6 節。

## 1. 測り方

- 当方: 印なしの既定 (ビルド 833915b64。GU3W は src が同じ 3ccbe7a63a、Ei45 は同じ de6edc1eb)、1T・種 1。
  - 時間の上限は 600 秒のまま。根の発見法の枠 (ROOTCAP) が時間の上限で決まるので、gapsplit とそろえる。
  - 最初の版は時間の上限を「根の秒 + 20」にしていて、根の sub-MIP の時間の枠が変わってしまった。その版の結果は捨てて回し直した。
- HiGHS 1.16.1 (highspy)、1T。
  - **注意 (2026-12-23 追記、submipdiff_20261224)**: highspy 1.16.1 は単独の MIP の求解で `objective_bound` を無限大に戻す (1.15.1 のソースにはこの処理がない)。
    だから hsub・hfull・段 C の HiGHS には打ち切り値が効いていない。hsub は `submip` の印も立たないので、中身は「設定を軽くした外側の求解」。結論の向きは submipdiff の打ち切り値つきの測り直しと同じ。
  - HiGHS のソース (v1.16.1 の `HighsPrimalHeuristics.cpp`・`HighsMipSolverData.cpp`) を読んで仕組みを確かめた。
- 台: H7if (12 問)・GGo5 (neos-933966・turia・dano3_3)・GU3W (dano3_5・satellites2・neos-848589)・Ei45 (nursesched・uccase9・bab2)。

### 段 A (`a.py`、`res_a_<台>.jsonl`、`logs/`、集計 `summ_a.py` → `summ_a.md`)

1. 当方を `ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_DIAG_SUBMIPDUMP` で回し、根の終わり + 30 秒で止める。
   書き出しの記録 (`logs/<問題>_sub.jsonl`) には、呼んだ時刻・固定の数・ノードと時間の上限・打ち切り値・その時の暫定解・当方の結果がある。
2. 根の sub-MIP (最初の 12 本まで) を 4 通りで解く。
   - osub: 当方の sub-MIP の形 (`ENOMOTO_MIP_DEBUG_AS_SUBMIP=1`、上限は記録のまま)。元の回の近似の再現。
   - hsub: HiGHS の `solveSubMip` と同じ設定。presolve on・`mip_heuristic_effort` 0.8・`mip_max_nodes` 200・`mip_max_leaves` 500・
     `mip_max_stall_nodes` 12・`mip_pscost_minreliable` 0・symmetry off・`objective_bound` = 当方の打ち切り値。30 秒まで。
   - hfull: HiGHS の既定 (打ち切り値だけ同じ)、30 秒。
   - oout: 当方を外側の求解として (`ENOMOTO_MIP_CUTOFF`)、30 秒。
3. HiGHS を元の問題で、根の発見法を 1 つずつ切って回す (`mip_heuristic_run_rens=false`・`..._root_reduced_cost=false`)。

### 段 C (`c.py`、`res_c.jsonl`)

段 A で hsub が最適値を出した sub-MIP を、hsub の設定から 1 つずつ変えて解く。
変えたのは、手間 0.05 (HiGHS の外側の既定)・手間 0・presolve off・RENS 切・RINS 切・root reduced cost 切・ノード上限 1 万。

### 段 B (`b.py`、`res_b_H7if.jsonl`)

当方を 7 つの腕で回し、`ENOMOTO_MIP_TRACE_INC` の `MIP-INC` が最適値に届いた時点で止める。
届かなければ min(600, gapsplit の秒) + 30 秒で止める。腕は次の 7 つ。
- def (既定)
- nooutcome (`ENOMOTO_MIP_NO_SUBMIP_OUTCOME_STOP=1`)
- nodes10 (`ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT=10`)
- nostop (`ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=0`・`ENOMOTO_T_MIP_SUBMIP_STALL=1e9`)
- subouter (`ENOMOTO_MIP_SUBOUTER=1`)
- sbon (`ENOMOTO_T_MIP_SUBMIP_RELIABLE=-1`)
- hsall (`ENOMOTO_MIP_SUBMIP_HIGHS=1`)

固定の割合は変えなかった。段 A で、当方の固定のままでも HiGHS なら届くと分かったため。

## 2. HiGHS の根の sub-MIP の仕組み (ソース v1.16.1)

- 根 (`evaluateRootNode`):
  1. `rootReducedCost` (簡約費用で固定した sub-MIP)
  2. 根の LP をもう一度解く。界が変われば分離をもう 1 ラウンド
  3. `RENS`
  4. もう一度 LP と分離
  5. 暫定解がなければ feasibility pump

  RINS は木の中の dive (`HighsMipSolver.cpp`、暫定解があるとき) で回る。根では回らない。
- RENS・RINS は、潜って固定を目標の割合 (`determineTargetFixingRate`) まで進めてから sub-MIP を解く。
  - 目標の割合は乱数で 0.6 前後。成功・実行不能の観測で動く。
  - 固定の割合が 0.1 未満なら sub-MIP にせず、深さ優先で探す。
  - 失敗すると割合を半分にしてやり直す (`subMipShouldRetry`、LP の反復の予算の中で)。
- `solveSubMip` の設定:
  - 前処理 on。発見法の手間 `mip_heuristic_effort` 0.8 (外側の既定 0.05 の 16 倍)。symmetry off。
  - ノード上限 200 + 外側のノード数/20、葉の上限 500、停滞 12 ノード。`mip_pscost_minreliable` 0 (強分枝しない)。
  - 時間は残り時間を全部渡す (ノードで止める)。打ち切り値は外側の upper_limit、ギャップ 0。
  - 外側の clique 表・含意・pseudocost を引き継ぐ。根の基底を渡す。
  - sub-MIP の中でも根の発見法と木の中の RENS・RINS が回る (入れ子)。
- 当方の根の sub-MIP の既定 (`ENOMOTO_MIP_SUBMIP_HIGHS` の既定 `-s`):
  - 前処理・根のカットを親と同じにし、時間は残り時間を渡し、sub-MIP の中でも RENS を回す。
  - ノード上限 500 (または 200 + ノード数/20)。成果連動の打ち切り (`ROOT_SUBMIP_CTL`)・解なしの打ち切り (250 ノード) がある。
  - 根の発見法の枠 (ROOTCAP) で 1 本の時間が切られる。turia は 1 本 6 秒。

## 3. 段 A の結果 (21 問、`summ_a.md`)

| 当方の固定のままの解き方 | 最適値を出した本数 (70 本中) | 問題の数 |
|---|---|---|
| 当方の sub-MIP の形 (osub) | 0 | 0 |
| HiGHS の solveSubMip の設定 (hsub) | 11 | 6 |
| HiGHS 既定 30 秒 (hfull) | 9 | 5 |
| 当方を外側の求解として 30 秒 (oout) | 4 | 4 |

当方の固定のままで HiGHS が届く 6 問:

| 問題 | 当方の sub-MIP (状態・値) | HiGHS の sub-MIP (ノード・秒) | 当方を外側として 30 秒 |
|---|---|---|---|
| qnet1 #0 | 64 ノードで止まる (状態 NodeLimit)、17143 (osub 16046.7) | 1 ノード・0.5 秒で 16029.7 (最適) | 16029.7 |
| neos-1171448 #0・#2 | 56〜142 ノードで −271・−272 | 1〜101 ノード・19〜29 秒で −309 (最適) | #2 は −309 |
| h80x6320d #0 | 153 ノードで 12273.8 | 0 ノードで 6382.1 (最適、30 秒) | 6382.1 |
| mushroom-best | 当方は 15 秒に RINS で見つける | 同じ固定で最適 | 最適 |
| neos-933966 #0 | TimeLimit (枠 57 秒、175 ノード) で 265144 (osub 323) | 43 ノード・12 秒で 318 (最適) | 324 |
| neos-4413714-turia (12 本中 5 本) | 1 本 6 秒の枠で 92.97 など | 1 ノード・2.6〜29 秒で 45.37 (最適) | 56〜90 |

- 当方の固定には、多くの問題で最適解が入っている。足りないのは、その固定の中から最適解を取り出す力。
- 当方を外側の求解として解いても、turia・neos-933966 では HiGHS の sub-MIP に及ばない。当方の求解そのものが、この大きさの部分問題で弱い。
- HiGHS の根の発見法を 1 つずつ切ると (`highs_norens`・`highs_norrc`)、多くの問題では残った方が根で最適値を出す。
  RENS も root reduced cost も、どちらも最適値を出せる。
  - neos-848589・nursesched・uccase9・bab2 は、どちらを切っても 600 秒以内に届かない。

## 4. 段 C の結果 (HiGHS の sub-MIP の中で何が効くか、`res_c.jsonl`)

| 問題 #sub | base | 手間 0.05 | 手間 0 | presolve off | RENS 切 | RINS 切 | rrc 切 | ノード 1 万 |
|---|---|---|---|---|---|---|---|---|
| qnet1 #0 | 最適 (1 ノード) | 最適 | 最適 | 最適 (22 ノード) | 最適 | 最適 | 最適 | 最適 |
| neos-1171448 #0 | 最適 (24 秒) | −304 | −304 | −307 | −300 | −304 | 最適 | 最適 |
| neos-1171448 #2 | 最適 (101 ノード) | −305 | −305 | −308 | −307.8 | −304 | 最適 | 最適 |
| h80x6320d #0 | 最適 | 最適 | 最適 | 最適 | 最適 | 最適 | 最適 | 最適 |
| mushroom-best #0 | 0.0553 (最適の値、上限で止まる) | 0.0632 | 0.0632 | 0.0553 | 0.0553 | 0.0711 | 0.0553 | 最適 (1087 ノード) |

- qnet1・h80x6320d: sub-MIP の根 (前処理・カット・LP) だけで届く。当方の sub-MIP は同じ固定で 64〜153 ノード探して届かない。
- neos-1171448: 発見法の手間 0.8 と、sub-MIP の中の RENS・RINS (入れ子) が要る。前処理を切っても届かない。
- mushroom-best: 手間と RINS で値が変わり、ノード上限を外すと最適まで詰める。

## 5. 段 B の結果 (当方の印を 1 つずつ、最適値に届いた秒、`res_b_H7if.jsonl`)

| 問題 | def | nooutcome | nodes10 | nostop | subouter | sbon | hsall | (HiGHS) |
|---|---|---|---|---|---|---|---|---|
| qnet1 | 4.4 | 3.7 | 4.2 | 3.7 | 4.5 | 2.9 | 3.7 | 0.6 |
| neos-1171448 | 42.2 | 53.2 | 41.3 | 39.6 | **22.9** | 43.3 | 39.9 | 29.1 |
| h80x6320d | 32.8 | 33.2 | 34.9 | 51.5 | 34.5 | 36.3 | 36.8 | 13.1 |
| neos17 | 10.6 | 10.8 | 11.0 | 15.5 | 17.7 | 13.3 | 10.2 | 2.1 |
| mushroom-best | 24.6 | 28.2 | 23.5 | 22.6 | 23.6 | 24.4 | 23.2 | 9.1 |
| neos-933966 | 143.4 | 141.5 | 140.2 | 143.6 | 144.3 | 届かず (146 秒で止め、10339) | 140.2 | 20.1 |
| dano3_3 | 83.8 | 84.6 | 84.5 | 83.7 | 82.0 | 82.2 | 81.2 | 53.5 |
| neos-4413714-turia | 422.3 | 424.4 | 420.0 | 398.0 | **331.0** | 届かず (455 秒で止め、46.55) | 391.0 | 25.7 |

- 1 つの印ではっきり縮むのは subouter の neos-1171448 (42 → 23 秒) と turia (422 → 331 秒、HiGHS の 26 秒には遠い) だけ。ほかは揺れの幅 (±10%) か、遅くなる。
- turia の既定は、gapsplit の回では 107 秒で最適値に届いていた。この回は 422 秒で、同じ種・同じビルドでも時刻の揺れが大きい (根の sub-MIP の時間の枠が壁時計で決まるため)。
- SUBOUTER は前の調べ (analysis/slow_coll_20261219/hsfast.md 12 節) で、P58 で遅くなるため既定切で閉じた印。

## 6. 見立てと次の一手の案

1. 単独の要素では縮まない。
   - ノード上限・打ち切りの規則・強分枝・固定の割合のどれも、1 か所を HiGHS に合わせただけでは届かない。
   - hsfast.md 11 節 (neos-555424) で「サブ MIP の設定のどれもが少しずつ効く」とした見立てと同じ。
2. 伸びしろは集中している。当方の sub-MIP が HiGHS の sub-MIP 並みに解けたとしても、大きく縮むのは turia と neos-933966 の 2 問。
   - どちらも固定の後の部分問題が大きい: turia は約 19 万列中 2 千〜1.5 万列が自由、neos-933966 は 3 万列中 2〜4 千列が自由。
   - HiGHS は sub-MIP の根で最適値を出す。当方は外側の形で解いても届かない。
   - **この 2 問の部分問題 (書き出せる) を、当方の外側の求解と HiGHS で比べ、根のどこ (前処理・LP・カット・発見法) で差が付くかを見る**
     のが、成果 ÷ 手間で一番よい次の一手。
3. 残りの 7 問 (sub-MIP の前に当方が最適値を持つ) と 8 問 (当方の固定では届かない) は、sub-MIP の解く力の直しでは縮まない。
   - 前者は根までの時間と証明 (gapsplit の (r)・(b))。
   - 後者は、根の LP・カットの後の点 (HiGHS の RENS の元になる点) と再スタートの差。nursesched・uccase9・bab2 は HiGHS も 300 秒以上かかる。
