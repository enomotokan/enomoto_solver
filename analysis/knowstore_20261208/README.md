# 節・含意・学んだ制約の溜め場所の地図と、1 か所に溜める形の設計の案 (親 HEAD5 の依頼、利用者の了承、12-08)

この段では、コードは変えていない。地図はコードを読んで作った (Explore 4 本で手分けし、正しさに関わる所は自分で読み直した)。
行番号は 12-08 の `ccr-1beed81b-ex0uhq` (この記録の commit の親) のもの。CP-SAT は、GitHub の `ortools/sat` のヘッダ
(clause.h・synchronization.h・implied_bounds.h) を読んだだけで、.cc は読んでいない。

言葉:
- 「大域」は、元の問題のすべての実行可能解で成り立つもの。
- 「打ち切り値つき (U つき)」は、目的値が U より良い解でだけ成り立つもの。
  - 目的の行・刈りの上限・被約費用・LP の下界 ≥ 打ち切り値を使って導いたもの。
  - 木の衝突は、ほぼ全部これ。

## 1. 地図: 溜め場所

### 1.1 節 (長さを問わない、境界の文字の論理和)

| 溜め場所 | 定義 | 中身 | 書く | 読む | 作り直す・捨てる | スレッドの間 | 有効の範囲 (印) |
|---|---|---|---|---|---|---|---|
| 木の衝突の溜め `lit_conflicts` (`LitConflictPool`) | conflict_pool.rs:182、solver.rs:2113・8623 | 文字 `(列, 上か, 値)` の節。整列・ハッシュで重複を除く。年齢・LBD (既定は長さ)・使った数・出どころの印 (取り込み・LCG・潜り・像・持ち越し。数えるため) | `add_lit_conflict` solver.rs:31940。木の衝突 (行にするには長い・一般整数を含む、32086〜32142)、取り込み (`sync_learned` 32068)、LCG の節 (11297・24672〜24684・25029)、`RESTART_LITS` (15069) | ノードの伝播 (既定は列の索引、LCG1 `w`・TPOOL で 2WL、conflict_pool.rs:1052・1219)、大域の走査 (TC `l` solver.rs:33249)、CONFCUT (14707) | 5000 本 (`ENOMOTO_T_MIP_LIT_CONFLICT_POOL`)。既定は満杯で古い順に上書き (輪、761〜771)。年齢 1000 で消す (326・1103)。LCG1 `b` は LBD の悪い半分を捨てる。TPOOL (既定は切) は木・LCG の分けと (使った数+1)/LBD で半分。再スタートで捨てる (LCG1 `k` なら持ち越し) | スレッドごと。初めて使ったときに共有の記録 `Learned` へ出す (`used_buf` 1125、solver.rs:31889) | **印なし**。出どころの印は有効の範囲を表さない |
| 共有の記録 `WorkPool.learned` | solver.rs:3369・4237 | `VecDeque<(tid, 品)>`。品は `Proof(係数, 定数, obj)`・`Lits`・`Cut` | `learned_push` 4776 | `sync_learned` 32038 (64 ノードごと、18640〜18654)。読み手ごとの位置、自分の品は飛ばす | 最後の 2 万品 (`ENOMOTO_T_MIP_TREE_LEARNED_MAX`)。遅い読み手は黙って取りこぼす (32042) | Arc + Mutex、全部の木のスレッド | Proof だけ `obj` の印。Lits・Cut は印なし |
| LCG の節の溜め `Engine.pool` | lcg.rs:466・550 | 同じ型、2WL + LBD、1 万本 (`POOL_CAP` 51) | 1-UIP (1759)、葉の否定 (2203)、`add_learned` (葉の LP の証明、639)、`import_clauses` (木から、672)、試しの単位 (904)、clause_simp (743・1860) | LCG の伝播 (1472)・矛盾 (1478)、`clause_ranks` (731、PRELCG の `S`) | 満杯で LBD の悪い半分を捨てる。LCG の再スタートごとに順位で減らす (LCGX `c`)。`retain_clauses` (692)・`reset_pool` (715) で作り直す | Engine ごと LCG のスレッドへ移す (solver.rs:24712) | **混ざる**。打ち切り値つきは Engine 全体の印 `obj_dep` (502) だけ。決定の否定を含む「汚れた」節 (1755・2220) もある。節ごとの印なし |
| `spool` | lcg.rs:519 | 対称性の約束 (辞書順の代表) に頼る節 | 1759・1786・2200 | 伝播 1503 | 704・722・1122・1167 で捨てる | 出さない | 対称性の約束の下だけ (正しく出さない) |
| `ipool` | lcg.rs:521 | 学んだ節の、対称性の生成元による像 | 1770 | 1549 | `spool` と同じ | `Out.learned_img` で出す (1775) | 大域 (元の節が大域なら) |
| `held` | lcg.rs:529 | (仮の番号, 節) | 葉の待ち行列のとき 2288 | `resolve` 623 | 確かめが済むと出す。葉の LP が答えないと捨て、Engine を汚れにする (624〜628) | Outbox へ | 仮の葉に頼る |
| LCG の書き出し `Out.learned` ほか | lcg.rs:351〜379 | 呼びごとの書き出し | 1738・1751・1775・2215 | 呼び手 | 呼びごと | — | 出すのは `global && !tainted && !marked && 長さ ≤ max_len` (1737)。**打ち切り値つきかは記録しない** |
| `Under::Unsat{core, cutoff}` | lcg.rs:338 | 仮定の下の矛盾の核 | 1226・1911・2257 | LCGNODE (solver.rs:25516) | 呼びごと | — | **印あり** (`obj_dep.then_some(u)`) |
| LCG のスレッドの `Shared` | lcgthread.rs:138 | `out: Mutex<Outbox>` (節・LBD・履歴・最良解)、`limit: AtomicU64`、`phase`、`closed: AtomicBool`、`LeafQ` | LCG 側 865〜872・903。木側 `post_limit` 248・`note_incumbent` 260・`post_phase` 309 | 木側 `take` 315 (solver.rs:24768)、LCG 側 `limit()` 631〜638 | `lcgt_drain` のたびに空にする | Arc + Mutex + 原子。節・解・閉じた印は LCG → 木、上限・位相は木 → LCG | 節に印なし (2.2 の R1) |
| PRELCG の `State` | prelcg.rs:164 (thread-local `ST` 101) | `eng`、`valid` (199)、`feas_units`・`feas_equiv`、`sol`、`obj_dep` (210、1 つの印) | `valid.extend` (933 は打ち切り値つき、952 は実行可能性だけ)、`reset_pool` 768・1019 | `take_for_solver` 1364、`stash_for_restart` 501、`after_detect` 1521 | 主の前処理ごと | thread-local、0 番のスレッドへ移す | **混ざった列に節ごとの印なし**。`obj_dep` と `SOL_OK` (1373・508)・`dep` (830・1025) で門を作る |
| `CARRY`・`PENDING` | prelcg.rs:477〜490 | `Carry { n, lo, up, cl, eff }` | 501〜520、`note_restart` 524 | `round` 748〜770 | 再スタート 1 回だけ持ち越す | thread-local | `State` と同じ門 |
| `Waste.pool` | lcgwaste.rs:47 | 診断の写し、減らさない | `add` 82 | 104・184 | 求解の間 | 0 番だけ | 診断だけ |

### 1.2 長さ 2 (含意・衝突の組) と同値

| 溜め場所 | 定義 | 中身 | 書く (出どころ) | 読む | 作り直す | スレッドの間 | 有効の範囲 (印) |
|---|---|---|---|---|---|---|---|
| `MipProblem.conflict_edges` | problem.rs:35 | 文字の組 `(u32,u32)` (2j は x=1、2j+1 は x=0。「両方は真でない」) | 前処理のプロービング (mod.rs:11440〜12416、上限 11431)、PRELCG (prelcg.rs:1204)、再スタート (solver.rs:33969 引き継ぎ・33973 LEARN2 `r`)。列の付け替え (mod.rs:2175・5613、compsplit.rs:145) | クリークのグラフ (mod.rs:5335・6856・8987・14168、separation.rs:1029、heur_scip.rs:1073)、Domain の表 (LEARN2 `p` solver.rs:7772、mod.rs:8980、heur_scip.rs、fixmore.rs:66)、SCCEQ (mod.rs:12320、prelcg.rs:1211) | 前処理のプロービングごとに作り直す (既定では空から)。KEEP_IMPLICATIONS・CLQPRB・PRBWORK・RSTLOOSE `i` のときだけ持ち越す。木の間は変えない | `p` の一部、読むだけで共有 | プロービング・PRELCG の分は大域。LEARN2 `r` を入れると打ち切り値つきが混ざる。**印なし** |
| `MipProblem.implied_bounds` | problem.rs:38 | `(j, v, k, 上か, b)`: x_j=v ⇒ x_k ≤ / ≥ b | プロービングだけ (mod.rs:12435) | 含意の境界のカット (separation.rs:8480〜8490、根)、VB_IMPL、IMPLAGG、PRELCG の診断 | プロービングごと。**再スタートの問題には渡さない** (solver.rs:33966 は `conflict_edges` だけ写す) | `p` で共有 | 大域 |
| `PROBREP_LAST` | mod.rs:12488 | 組・含意の境界・列の状態の写し | 成果のなかったプロービングの終わり | プロービングを飛ばすとき (11270〜11286) | 前処理をまたぐ | thread-local | 大域 |
| `Domain.impl_adj` | domain.rs:228 | `Arc<Vec<Vec<u32>>>` 文字ごとの隣り。重複を許す | `add_implications` 739。プロービング、LEARN2 `p`、**根の目的のプロービング (既定、solver.rs:30840)**、LEARN2 `t` (31992) | 伝播 (domain.rs:1010)、衝突の説明 `impl_expl` (1662: 辺は大域として説明を空にする) | 木: 求解の始めに作り、根・木で足していく。再スタートで失う | Arc の書き写し (`make_mut`)、スレッドごと | **混ざる**。根の目的のプロービングの辺は打ち切り値つき (30816〜30818 の注のとおり)。印なし |
| `Domain.bimpl` | domain.rs:233・242 | 文字 → (列, 上か, 値) と逆引き | 目的のプロービング HULL=2 だけ (solver.rs:30959) | 伝播 (domain.rs:1063、対偶も) | 根、スレッドごと | Domain ごと | 打ち切り値つき |
| `Solver.learned2` | solver.rs:2115 | 組 `(u32,u32)` | `add_lit_conflict` 31977〜31996 (長さ 2 の 0-1 の節。自分・取り込み・LCG。LCGSYM の像は除く)。LEARN2 か SCCEQ `r` のときだけ | クリークの作り直し (separation.rs:1012)、再スタート (solver.rs:33912〜33973) | 木の間は増えるだけで重複も除かない。再スタートで読む | スレッドごと (取り込み分も入る) | 打ち切り値つき (mod.rs:214 の注)。印なし |
| `CliqueGraph` | clique.rs:9 | 文字ごとの隣り (整列・重複なし)。CLQROW では長いクリークの行も | `build_with_stop` 52: 行 (2 つずつのナップサックの衝突の確かめ) + `conflict_edges` (+ `learned2`) | クリークのカット (clique.rs:281)、カットの伸ばし (separation.rs:912)、vbounds、VBCLQ (solver.rs:30339)、前処理のクリークの行の伸ばし (mod.rs:6856)、支配 (14168) | 前処理: その都度作る。木: スレッドごとに一度 (separation.rs:1008)。PreStruct の写し (DEPDROP=s) を共有 | Arc | 行と `conflict_edges` は大域。LEARN2 `t` では打ち切り値つきが混ざる。根の目的のプロービングの辺は入らない |
| `LogicView` | logic.rs:30 | 節・AMO (`BLit`、行の印つき)、2WL、文字ごとの AMO | `build` 64: 節・AMO と同じ意味の 0-1 の行だけ (solver.rs:11244・15062・24720・24830・31203、sideflow.rs:75) | `propagate` 186 (LCG の中 lcg.rs:1222、probe_sweep、clause_simp) | 大域の境界から遅れて作り、`Solver.logic` にしまう | LCG のスレッドは自分のを作る | 大域 (理由は元の行)。プロービングの組は見ない |
| SCCEQ (`scceq.rs`、FcsJ) | scceq.rs:117 (`G`)、34 (`State`) | 文字の節点 0..2n と行の鎖の補助節点 (`add_rows` 146) の有向グラフ (CSR)。`extra` (覚えた組) | `run` 268: 自由な 0-1 列の組 (a→¬b・b→¬a)、`extra` (`note_pairs`: PRELCG prelcg.rs:1209、再スタートの `learned2` solver.rs:33959)、行 | 出力 `Out` (107): 同値 (代表 = 番号の小さい文字)、固定 (根が ¬l に届く)、矛盾 (x と ¬x が同じ成分)、`u` なら推移で導ける組を落とす | 毎回作り直す (差分なし)。入力の印が同じか、手間の予算 (`allowed` 256) なら飛ばす | thread-local。`map_cols` で再スタートの列の詰めに合わせる (solver.rs:34200) | 入力次第。`note_pairs` の約束は「大域で正しい組だけ」(scceq.rs:55) だが、`learned2` は打ち切り値つき (2.3 の R1-3) |

### 1.3 線形の制約・カット・境界

| 溜め場所 | 定義 | 中身 | 書く | 読む | 作り直す・捨てる | スレッドの間 | 有効の範囲 (印) |
|---|---|---|---|---|---|---|---|
| `LinPool` (H7if) | linlearn.rs:332、`Engine.lin` lcg.rs:533 | 行 Σa x ≤ rhs (c-MIR で強めた Farkas・双対・目的の行)。LBD・使った数・年齢 | `learn` 424 (lcg.rs:2075)、`learn_obj` 458 (lcg.rs:1353、目的の行 c x ≤ u)、`offer` 573 | LCG の伝播だけ (lcg.rs:1414〜1464) | `POOL_CAP`。満杯で (使った数+1)/LBD の悪い半分。`retain_clauses` で作り直す (lcg.rs:707)。既定は切 (`ENOMOTO_MIP_LINLEARN`) | 出さない | `learn_obj` は rhs = その時の u で固める。**印なし** (打ち切り値は締まるだけなので今は安全) |
| LCG の `rows` | lcg.rs:505 | 木の双対の証明 `(係数, k, is_obj)` | `set_rows` 963 (solver.rs:11544、LCGSHARE `p`) | LCG の伝播。`is_obj` なら rhs = u − k | 送るたびに置き換え | 木 → LCG | **印あり** (`is_obj`) |
| 双対の証明の溜め `dual_proofs` | solver.rs:1951 | `(係数, 定数, obj)` | `push_pool_row` 29445。短い 0-1 の衝突も行にする (`add_conflict_lits`、32155 で `obj=false`) | `apply_dual_proofs`、`proof_rhs` 32162 (`obj` なら rhs を今の刈りの上限から)、CONFCUT・TREE4、LCGSHARE `p` | 自分 2000・取り込み 500。時計で古くする (29343)。**再スタート・写しでは捨てる** | 3 回使うと `Learned` へ (29420〜29441) | `obj` の印あり。ただし衝突から作った行は打ち切り値つきでも `obj=false` の定数 |
| カットの溜め `cut_pool` | solver.rs:1938〜1946 (注は「大域的に成り立つ」)、CSR の写し 2164〜2179 | 行 a x ≤ rhs、ノルム・年齢。伝播だけの行の印 `pool_prop` | `add_to_pool` separation.rs:5147 (係数を最大 1 にそろえたハッシュで重複を除く)、分離の各所、背景・ROOTRACE、取り込み 32072、再スタート 15086、証明の CMIR 29334 (上限なし) | 違反のカットを LP に戻す (`pool_select_round` 5317)、溜めの伝播 (solver.rs:31243〜31823、既定)、再スタート・写し | 年齢 (`age_pool`)。年齢で捨てるのは `ENOMOTO_MIP_POOL_EVICT` のときだけ。既定は満杯なら新しいカットを断る | `LearnedItem::Cut` で共有 (`tree_share_cuts` 既定) | 大域の境界 (打ち切り値で締まったものを含む) の上で作る。証明の CMIR・cutconf `m` は打ち切り値つき。**カットごとの印なし** |
| 大域の境界 `Domain.global_lo/up` と `WorkPool.bounds` | domain.rs:928〜969 `tighten_global`、solver.rs:3364 | 列ごとの上下 | 根の被約費用の固定 (22395)、大域の目的の伝播 (22469)、`lp_probe_cutoff`、objprobe、長さ 1 の衝突 (31957)、`globalfix_root`、fixmore・treefix・rcstrong・vbclq・heur_ipm・lcg.rs:1176 など | 全部 | 再スタートで新しい問題の列の境界になる (solver.rs:33831〜33964) | `sync_global_bounds` (36813、64 ノードごと) で両方向に混ぜる | 実行可能性による締めと打ち切り値による締めが**区別なく混ざる** |
| 根の被約費用の表 | `root_redcost`・`t4_rc_extra` solver.rs:1683、`rcstrong` `SharedRoot` | `(z, (列, 側, d, 境界))` | 根 | 22395〜22436 で今の打ち切り値から差を計算し直す | 求解ごと | `WorkPool.rcs_root` | **打ち切り値を引数にする形** (正しい手本) |
| `Par4Shared.fixes` | solver.rs:5670 | `(列, lo, up, 使った打ち切り値)` | 手伝いのスレッド | 主 (35955: 保存した打ち切り値 ≥ 主の今の値のときだけ使う) | — | 手伝い → 主 | **印あり** (正しい手本) |
| `TreeSnapshot`・`Portfolio.cuts` | solver.rs:36023、2251 | 境界・カット・`valid_below` | 写し・ポートフォリオ | 二分法などは `t ≤ valid_below` のときだけ (mod.rs:2604) | — | あり | **印あり** (正しい手本) |
| `LbBoard` | lbboard.rs:34 | 源ごとの証明済みの下界 | | | | 原子 | 約束: 打ち切り値つきの下界は `min(v, z)` で書く。既定は切 |
| 再スタートの持ち越し (`RESTART_*`) | mod.rs:2736〜2763、`RESTART_LITS` 2742 | 解・カット・節・MCF・擬似費用・基底など | solver.rs:34000〜34141 | 15007〜15110 | 子の求解の後で消す (34234〜34241) | 同じスレッド (再帰) | `RESTART_LITS` だけ確かめがある (34088〜34094: 刈りの上限が自分の暫定解と利用者の打ち切り値だけで決まるときだけ持ち越す)。カット・`learned2`・境界は確かめなし。新しい問題の打ち切り値は `prune_limit().min(cutoff)` で引き継ぐ (34007) |
| hnf の `TABLES`・`OBJ_LATS` | hnf.rs:83〜106・502〜526 | 合同式の表・目的の格子 (行の指紋・n・費用の指紋で引く) | | `tighten_global` の丸め (domain.rs:952) | プロセスの間ずっと | 全スレッド・全求解 | 大域。ただし指紋に整数性・尺度が入らない |

## 2. やりとりの道と、危ない所

### 2.1 道の一覧

| # | 道 | 場所 |
|---|---|---|
| 1 | 木の衝突の解析 → `dual_proofs` (50 文字以下の 0-1 か一般整数 1 本) か `lit_conflicts` | solver.rs:32078〜32155 |
| 2 | `lit_conflicts` の長さ 1 → 大域の境界 | 31957〜31967 |
| 3 | `lit_conflicts` (使ったもの) → `Learned` → ほかのスレッドの `lit_conflicts` | 31889〜31901、32038〜32072 |
| 4 | `dual_proofs` → `Learned` (`obj` つき) → ほかのスレッド | 29439・29459 |
| 5 | カットの溜め → `Learned` → ほかのスレッドのカットの溜め | 32072 |
| 6 | LCG の `pool` → 0 番の `lit_conflicts` → 3 でほかのスレッドへ | 11275〜11297、24672、25029、lcgthread.rs:219 |
| 7 | 木の `lit_conflicts.since()` → LCG の `pool` (LCGSHARE `c`) | 11539〜11542、lcg.rs:672 |
| 8 | `dual_proofs` → LCG の `rows` (LCGSHARE `p`、`obj` を保つ) | 11544〜11547、lcg.rs:963 |
| 9 | 大域の境界 → LCG (LCGSHARE、`reset_domain`) | 11523〜11534 |
| 10 | LCG の目的・証明の行 → `LinPool` (LCG の中だけ) | lcg.rs:1353・2075 |
| 11 | LCG のスレッドの解・閉じた印 → 木 (`try_incumbent`、`root_dead`) | 24775・24793 |
| 12 | 木の刈りの上限・暫定解・位相 → LCG のスレッド | 24784〜24790 |
| 13 | 前処理の LCG → 前処理 (単位・組・同値、`prechain::lcg_give`) | prelcg.rs:1063〜、1204、1352 |
| 14 | 前処理の LCG → 木 (`take_for_solver` → `hy_lcg`、既定は長さ 1 だけ木の溜めへ、`S` で長い節も) | prelcg.rs:1364、solver.rs:11344〜11372 |
| 15 | 前処理の LCG → 再スタートの前処理 (`CARRY`) | prelcg.rs:501・524、solver.rs:33987 |
| 16 | プロービング → `conflict_edges`・`implied_bounds` | mod.rs:12416・12435 |
| 17 | `conflict_edges` → クリークのグラフ → クリークのカット → カットの溜め | mod.rs:5335、separation.rs:1029 |
| 18 | `conflict_edges` → `impl_adj` (LEARN2 `p` だけ) | solver.rs:7772 |
| 19 | 根の目的のプロービング → `impl_adj`・`bimpl` (既定) | 30840・30959 |
| 20 | `lit_conflicts` の長さ 2 → `learned2` → `impl_adj`・クリークのグラフ (LEARN2 `t`) | 31988〜31994、separation.rs:1012 |
| 21 | `learned2` → `learned_edges` → 新しい問題の `conflict_edges` (`r`)・等式の行 (`e`)・SCCEQ (`note_pairs`) | 33912〜33973 |
| 22 | SCCEQ → 同値の代入 (`PROBE_EQUIV` → `substitute_probe_equiv` で x_k − x_j = 0 などの行を足して前処理し直す)・固定 | mod.rs:12317〜12338・8651 |
| 23 | `lit_conflicts` → `RESTART_LITS` → 新しい `lit_conflicts` (LCG1 `k`) | 34096・15069 |
| 24 | カットの溜め・LP のカット → `RESTART_CUTS` → 新しいカットの溜め・LP の行 | 34046〜34072・15082〜15100 |
| 25 | 大域の境界 → 新しい問題の列の境界 | 33831〜33964 |
| 26 | 0-1 の `lit_conflicts`・衝突の証明の行 → CONFCUT の候補 → LP・カットの溜め | 14682〜14709、separation.rs:5679 |
| 27 | clause_simp の短い節 → PRELCG の道で前処理へ | clause_simp.rs:28 |

### 2.2 取りこぼし (片方にしかない知識)

- **R2-1 木の溜めの輪**: 5000 本の輪で古い順に上書きする。LCGWASTE (analysis/lcgwaste_20261207 の 3 節) では、bnatt500 で LCG の節 8.9 万本のうち 7.8 万本が押し出された。0 番のスレッドの LP 秒の 39% (1T)〜70% (4T) が、その節で刈れたノードに使われた。順位で減らす TPOOL はあるが既定は切。
- **R2-2 共有の記録の輪**: `Learned` は 2 万品の FIFO。遅いスレッドは黙って取りこぼす。証明・節・カットが同じ容量を取り合う。
- **R2-3 LCG にだけある知識**:
  - `max_len` を越える節は LCG の `pool` にだけある (lcg.rs:1737)。
  - `LinPool` は外に出ず、`retain_clauses` で捨てる。
  - Engine が汚れると、`reset_pool` まで何も出さない。
  - LCGPASS は節を乱数で落とす。
- **R2-4 再スタートで失う**:
  - 既定 (LCG1 `k` なし) では、木の節は全部失う。持ち越しても年齢・LBD・使った数は持ち越さない。
  - 木の間の LCG の節・`dual_proofs`・`implied_bounds`・`impl_adj` (根の目的のプロービング) も失う。
  - 再スタートの後は、前処理の `valid`・大域の境界・LEARN2 の組だけが残る。
- **R2-5 含意が 1 か所にしかない**:
  - 根の目的のプロービングの含意は `impl_adj`・`bimpl` にだけあり、クリークのグラフ・`conflict_edges` に入らない。
  - SCCEQ の結果は木の表に入らない (設計どおり)。
  - `LogicView` と LCG は行だけを見て、`conflict_edges` を見ない。
  - 同値の代入の後の前処理 (mod.rs:8664 の `from_rows`) は、keep_impl でなければプロービングの組を落とす。
- **R2-6 PRELCG の門**: `!SOL_OK` で `valid` を丸ごと捨てる (prelcg.rs:1373)。節ごとの印がないので、実行可能性だけの節 (952) も一緒に捨てる。

### 2.3 打ち切り値つきの知識の取り違え

| # | 所 | 今の守り | 起きうること |
|---|---|---|---|
| R1-1 | 根の目的のプロービングの辺 → `impl_adj` (既定) | なし。`impl_expl` は説明を空にする (大域扱い) | 木の衝突はもともと打ち切り値つきなので、今は合っている。この辺をクリークのグラフ・前処理・再スタートへ渡す道を作ると誤る |
| R1-2 | `learned2` → 再スタートの `conflict_edges` (LEARN2 `r`)・**等式の行** (LEARN2 `e`) | なし (`RESTART_LITS` の確かめ 34088〜34094 がこの道にはない) | ほかのスレッドの共有の最良値で導いた組も入る。`e` では等式の行になり、暫定解や最適解を切りうる (既定は切) |
| R1-3 | `learned2` → SCCEQ `r` (`note_pairs`) → 同値の代入・固定 | なし。`note_pairs` の約束「大域で正しい組だけ」(scceq.rs:55) に反する | 1 つの組でも、取り違えは前処理の代入 (元に戻らない) に入る (既定は切) |
| R1-4 | CONFCUT・証明の CMIR・cutconf `m` → カットの溜め → `RESTART_CUTS` | 打ち切り値を引き継ぐ (34007) ことだけが守り。カットに印なし | 打ち切り値を引き継がない読み手 (サブ MIP、`RESTART_NO_INCUMBENT`、RESTART_REF) が来ると誤る |
| R1-5 | 大域の境界 → 新しい問題の列の境界 (25) | 打ち切り値を引き継ぐことだけ | R1-4 と同じ |
| R1-6 | 衝突から作った行を `obj=false` の定数で溜める (32155) | なし | 打ち切り値は締まるだけなので、今は安全。読み手が増えると R1-4 と同じ |
| R1-7 | LCG のスレッドが自分の解で `own_lim` を締める (lcgthread.rs:640〜651) → 節・閉じた印が木へ | LCG 側も同じ許容で実行可能を確かめる (lcgthread.rs:589 `is_feasible(FEASTOL)`)。木の `try_incumbent` (solver.rs:10676) と同じ確かめ | 木が解を断ったときだけ、木は持っていない解の打ち切り値で刈る。見込みは低いが、道として印がない |
| R1-8 | PRELCG の `valid` (打ち切り値つきと実行可能性だけが混ざる) → 前処理・木・再スタート | `obj_dep`・`SOL_OK`・`dep` の門 (prelcg.rs:824〜830・1025・1373・508) | 過去の誤答 4 件は、この型 (analysis/prelcg_20261206 の 13・14 節。14.5 の fuzz_sym 種 24 は、解を失った後に打ち切り値つきの固定を大域として前処理に返し、実行不能と誤った)。後から木が始めの解を断ったときは、持ち越しの節を捨てない (`after_detect` 1625 は `set_solution_accepted` を呼ばない) |
| R1-9 | 再スタートの確かめが道ごとにばらばら | `RESTART_LITS` だけ確かめがある | どの約束が正しいか (打ち切り値を引き継ぐので要らないのか、ほかの道が危ないのか) が書かれていない |

正しい手本は 4 つ: `Par4Shared.fixes` (使った打ち切り値を持つ)、`TreeSnapshot`・`Portfolio.cuts` の `valid_below`、
`dual_proofs` の `obj` (rhs を今の打ち切り値から計算し直す)、根の被約費用の表 (打ち切り値を引数にする)。

### 2.4 二重持ち

- 長さ 2 の節は 4 か所に持つ。`lit_conflicts`・`learned2` (重複を除かずに増える)・`impl_adj` (重複を許す)・クリークのグラフ。
- LCG の節は 3 か所以上に持つ。LCG の `pool`・0 番の溜め・ほかのスレッドの溜め・Outbox・`hist`・Waste。
  LCGSHARE `c` は木の節を LCG に戻す (LCG から来た節は除くが、学び直した節は除かない)。
- 証明の CMIR は、`cut_pool` (29334) と `dual_proofs` (29338) に 2 回入る。
- クリークのグラフは同じ材料から何度も作る (mod.rs:6856・8987・14168、heur_scip.rs:1073、木のスレッドごと)。

## 3. 設計の案: 知識の溜め (仮の名 `KnowStore`)

### 3.1 形

求解 (と再スタートの列) ごとに 1 つ。中身は長さで分けて 4 段にする。

| 段 | 中身 | 形 | 伝播 |
|---|---|---|---|
| K1 大域の境界 | 長さ 1 | 列ごとの lo/up と、締めの出どころの印 (下の 3.2) | 定義域の大域の境界 |
| K2 含意のグラフ | 長さ 2 の 0-1 の節、0-1 ⇒ 境界 (`implied_bounds`・`bimpl`)、AMO (クリークの行) | 文字ごとの隣り (追記の塊 + 区切りでの CSR)。同値は代表の表 (SCCEQ) | 木の伝播で全部見る (数が多くても速い) |
| K3 節の溜め | 長さ 3 以上の境界の文字の節 | `LitConflictPool` の 2WL + LBD・使った数・年齢 | 見張る節を選ぶ (3.3) |
| K4 線形の溜め | 学んだ行 (双対の証明、LinPool、衝突の行、カット) | 行 + 種類 (証明・カット・伝播だけ) | 溜めの伝播・LP に戻すカット |

- 木のスレッドの `lit_conflicts`、`dual_proofs`、`learned2`、`impl_adj` の学んだ分、`WorkPool.learned` は、どれも K の読み手と書き手になる。
  - 今の溜めは「見張る分の手元の写し」として残し、元帳は K に 1 本だけ置く。
- LCG の `pool` と LinPool は、LCG の中の手元の写しとして残す (速さのため)。K との行き来は 3.4 の区切りでする。

### 3.2 有効の範囲の印 (節・行・辺・境界のすべてに付ける)

- `scope: Global | Below(U) | Sym(gen) | Local(node)` の印を付ける。
  - `Below(U)`: 目的値が U より良い解でだけ成り立つ。U は元の目的の向きの値。刈りの上限の許容を含めた値で持つ。
  - 導く途中で打ち切り値に頼った節は `Below(その時の U)`、頼らなければ `Global`。
  - 頼ったかどうかは、理由をたどるときに目的の行・刈りの上限・被約費用・LP の下界 ≥ 打ち切り値の理由が出たかで決める。
    LCG の `obj_dep` を、Engine 全体でなく解析ごとに持つ形 (lcg.rs:1319 の今の印を、解析の 1 回ごとに 0 に戻す)。
  - 理由が両方に混ざれば、`Below(U)` の U は使った打ち切り値の最大 (最も緩い) をとる。
- 使うときの決まり:
  - 読み手は、自分の今の刈りの上限 L について `U ≥ L` (L が U 以下に締まっている) ときだけ使う。
    暫定解を失ったり、打ち切り値の緩いサブ MIP・`RESTART_NO_INCUMBENT`・RESTART_REF で読んだりすると、自動で使わなくなる。
  - 定式化に返す道 (3.5) は `Global` だけ。`Below(U)` は、U を作った解を新しい問題に持ち込むときだけ渡す。
    渡すときは `Below(U)` のまま渡し、新しい問題では打ち切り値つきの知識として扱う。
  - `Sym(gen)` は対称性の約束 (辞書順の代表を取る) を守る読み手だけ (今の `spool`)。
  - `Local` は溜めない (今の「汚れた」節・決定の否定)。
- U の値は、今の手本 (`Par4Shared.fixes`・`valid_below`・`proof_rhs`) と同じ物差し。新しい決め打ちの値はない。

### 3.3 木の伝播で見張る節の選び方 (LEARN2 の落とし穴を避ける)

LEARN2 の落とし穴 (analysis/learn2_20261205 の 3・5・7 節):
1. 長さ 2 の節を含意の表に入れると、行の理由のない伝播になり、衝突の解析が決定として扱う。
   節が短くなり、bnatt400 で平均の長さは 22.6 → 4.2、解析した衝突は 228 → 7327 に増えて、探索が乱れた。
2. 古い `conflict_edges` (後で代入されて固定された列) から誤答が出た (fuzz_objint の種 143・679・231)。

案:
- K2 の辺は、理由を持つ伝播として入れる。
  - 理由は「辺 (a, b) の番号」で、解析では ¬a の理由を「b と辺」とする。
  - 辺が `Global` なら、その辺自身は説明に要らない (今の `impl_expl` と同じ)。`Below(U)` なら、説明に刈りの上限の文字を足す
    (今の衝突の解析が目的の行を理由にするのと同じ形)。
  - こうすると、学ぶ節の有効の範囲 (3.2) も正しく伝わる。
- K3 で見張る節は、スレッドごとに上限 W 本。順位は (使った数 + 1) / LBD で、同じなら新しい順 (今の TPOOL・LinPool の `reduce` と同じ物差し)。
  - W は今の 5000 (`ENOMOTO_T_MIP_LIT_CONFLICT_POOL`) を引き継ぐ。新しい値はない。
  - 押し出した節も K の元帳には残る。区切りで順位を付け直して、また見張りに入れられる (輪の上書きで消える R2-1 を避ける)。
  - LBD の小さい節 (≤ 2、CP-SAT の「永く残す」層) は押し出さない。
- 列の付け替え・固定のたびに、K の中で固定された列の文字を外す (いつも真なら節ごと消す)。読み手ごとに確かめない (R2-4 の古い組の誤答の型を元から断つ)。

### 3.4 並列の読み書き (追記だけの道と、区切りでの取り込み)

- 書き手は、自分の手元の追記の塊 (スレッドごとの `Vec`) に足すだけにする。錠は取らない。
- 区切り (今の `sync_learned` と同じ 64 ノードごと、と LCG の区切りごと):
  1. 書き手は塊を K の追記の列 (append-only、番号つき) に移す。
  2. 読み手は「自分が最後に読んだ番号」から先を取り込む。
  - CP-SAT の `SharedClausesManager` と同じ形 (読み手ごとの位置 `id_to_last_processed_binary_clause_`)。
- 重複を除く:
  - 長さ 2 は正規化した組の集合で完全に除く (CP-SAT と同じ)。
  - 長い節はハッシュの指紋で除く (CP-SAT の `UniqueClauseStream`、近似でよい)。
- 輪で古い品を捨てない。全部の読み手が読み終えた塊だけを捨てる (CP-SAT の `batches_` の消し方)。R2-2 を避ける。
  - 容量は、塊の数で今の 2 万品と同じ程度にする。
- 大域の境界は今の `sync_global_bounds` のまま。各締めに 3.2 の印を付ける。

### 3.5 定式化に返す道

区切りのうち重いもの (根の終わり・再スタートの前処理・PRELCG の回の間) で、K の `Global` の部分から次を作る。

1. K1: 固定・境界 (今の長さ 1 の道と同じ)。
2. K2 → SCCEQ:
   - 同値の代入 (今の `PROBE_EQUIV` → `substitute_probe_equiv`) と、成分の矛盾による固定。
   - 推移で導ける辺を落とす (SCCEQ `u`)。
3. K2 → クリークの行:
   - クリークのグラフから極大のクリークを作り、強い (既存の行を支配する) ものを行として足す (CLQROW の形)。
   - クリークのグラフは K2 から作り、同じ材料から何度も作る所 (2.4) をまとめる。
4. K4 → 行:
   - 何度も使った `Global` の証明・カットを、再スタートの問題の行として足す (今の `RESTART_CUTS`)。

`Below(U)` の部分は、3.2 の決まりで、暫定解を持ち込むときだけ `Below(U)` として渡す。

### 3.6 CP-SAT との比べ (ヘッダを読んだだけ)

| CP-SAT | ここでの対応 |
|---|---|
| `BinaryImplicationGraph` (長さ 2 は `ClauseManager` に入れず、消さない。AMO も同じ表。`DetectEquivalences` で SCC の同値、`ComputeTransitiveReduction` は重いので途中でやめる) | K2 + SCCEQ。SCCEQ の手間の予算 (`allowed`) が「途中でやめる」に当たる |
| `ClauseManager` (2WL、学んだ節に `ClauseInfo{activity, lbd, ...}`、`KeepClauseForever`、遅れて消す) | K3 + 見張りの選び方 (3.3) |
| `SharedClausesManager` (長さ 2 は追記の列と読み手ごとの位置、長い節は塊と指紋で重複除き、LBD の閾値を合わせる) | 3.4 |
| `SharedBoundsManager` (今の境界と、区切りで混ぜた境界を分けて持つ) | 今の `WorkPool.bounds` + 区切り |
| `SharedResponseManager` の注 (目的の下界は大域で正しいが、上界は「今より厳密に良い解を探す問題」の値で大域ではない) | 3.2 の `Below(U)` |
| `ImpliedBounds` (文字 ⇒ X ≥ b を (文字, 列) ごとに最良だけ持つ。カットに使う。表が大きくなりやすい、とヘッダの TODO) | K2 の 0-1 ⇒ 境界 (`implied_bounds`・`bimpl` をまとめる) |

CP-SAT が打ち切り値つきの節を共有するかどうかは、.cc を読んでいないので確かめていない。
目的の上界は締まるだけなので、上界の下で学んだ節は、それより締まった上界の下でも成り立つ。ここでの `U ≥ L` の決まりと同じ考え。

## 4. 段取り

| 段 | 中身 | 土台 | 危険 | 手間 |
|---|---|---|---|---|
| 0 | 印だけ先に付ける | LCG の `obj_dep` を解析ごとにする。`learned2`・`lit_conflicts`・カットの溜め・大域の境界の締めに `scope` を付ける。数えるだけで道筋は変えない | 小さい。印の付け忘れは「打ち切り値つきを大域と書く」方向になるので、付け忘れの既定は `Below(今の L)` (安全側) にする | 中 (書く所が多い: 2.1 の 1・2・6・14・19・20・26) |
| 0b | R1-2・R1-3 の穴を、印で門にする | `learned2` → 再スタート・SCCEQ `r` の道に `RESTART_LITS` と同じ確かめを入れる (どちらも既定は切) | 小さい | 小 |
| 1 | K2: 含意のグラフ | SCCEQ のグラフ (FcsJ) を K2 の元帳にする。`conflict_edges`・`learned2`・根の目的のプロービングの辺・PRELCG の組を、印つきで 1 か所に集める。<br>木の伝播は理由つき (3.3)。クリークのグラフは K2 から作る。<br>SCCEQ に差分の受け入れ (`note_pairs` の先に、前の成分を土台にした足し込み) を足す | LEARN2 の落とし穴 (理由のない伝播で探索が乱れる) を、理由つきで避けられるかが要。辺が多い問題 (クリークの多い 0-1) で、伝播の速さとメモリが要る | 大。中心の作業 |
| 2 | K3: 長い節の溜め | 木の溜めを「見張りの写し + 元帳」にする。TPOOL の順位を既定の道に。共有の記録を追記の列 + 読み手ごとの位置に (3.4) | 見張りの選び方で木の道筋が大きく変わる。P58・P240 の 1T・4T の計測が要る | 中〜大 |
| 3 | K4: 線形の溜め | `dual_proofs`・LinPool・カットの溜めを、印つきの 1 つの行の溜めに。`obj` の形 (rhs を今の打ち切り値から計算し直す) を全部の行に広げる | カットの溜めは LP の大きさに効く。溜めの伝播の速さ | 中 |
| 4 | 定式化に返す道 | 再スタートの前処理・PRELCG の回の間に、K の `Global` の部分から固定・同値の代入・クリークの行・行を返す (3.5) | 前処理に入れたものは元に戻せない。印の取り違えは誤答に直結する。fuzz の型 (打ち切り値つきを混ぜる問題) を先に作る | 中 |

- 各段は、今までどおり既定を変えない試作の環境変数で入れる。誤答の確かめは、本当の 1T・4T の fuzz 一式
  (analysis/fuzzthreads_20261207) と、打ち切り値つきの知識が多く出る型の fuzz (目的の刻み・対称性・再スタートが起きる大きさ) で行う。
- 段 0 の印は、ほかのセッションの作業 (下の 5) とぶつかりにくい。先に入れておくと、それぞれの作業が印を前提に書ける。

## 5. ほかのセッションの作業とのつながり

| セッション | 作業 | つながり |
|---|---|---|
| EwwjY | prelcg.rs・lcg.rs (前処理の LCG) | PRELCG の `valid` に節ごとの印を付ける (段 0)。`SOL_OK`・`dep` の門を印の決まり (3.2) に置き換える。前処理への返し (同値・固定・組) は 3.5 の道に合流する。`obj_dep` を解析ごとにする変更は lcg.rs の中なので、手を入れる時期を合わせる |
| FcsJ | 被約費用の行・lcgthread.rs、SCCEQ | SCCEQ のグラフを段 1 の K2 の土台にする (差分の受け入れを足したい)。<br>被約費用の行は打ち切り値つきの典型なので、根の被約費用の表と同じ「打ち切り値を引数にする」形か `Below(U)` の印で K4 に入れる。<br>R1-3 (`note_pairs` に打ち切り値つきの組が入る) は段 0b で塞ぐ |
| H7if | linlearn.rs (LinPool) | LinPool は K4 の LCG 側の手元の写しになる。`learn_obj` の rhs を `u` で固めずに、`obj` の形 (rhs = u − k を毎回計算) にすると、`Below(U)` の印が要らなくなる。外に出す道 (R2-3) は段 3 |
| J4XT | lcgthread.rs の配分 | LCG のスレッドと木の行き来 (道 6・11・12) は、段 2 で区切りの追記の列に置き換わる。配分の手間の数え (ticks) はそのまま使える。R1-7 (LCG の解を木が断ったとき) の印は、配分とは別の所 (`on_solution`・`take`) に入る |
| LCGWASTE・lcgproof (Gzru) の調べ | LCG の節の効き | R2-1 (輪で押し出される) は段 2 の元帳 + 見張りの選び方で直る見込み。lcgwaste の診断は K の元帳から数え直せる |

## 6. まとめ

- 溜め場所は、節 11、長さ 2・同値 9、線形・カット・境界 10 以上。どれも打ち切り値つきの印の持ち方がばらばら。
  印を持つのは 4 つだけ (`dual_proofs` の `obj`、`Under::Unsat.cutoff`、`Par4Shared.fixes`、`valid_below`)。
- 今の安全は、ほぼ「打ち切り値は締まるだけで、再スタートでも引き継ぐ」ことに頼っている。
  この約束を外れる道 (R1-2・R1-3・R1-4・R1-7・R1-8) は、既定は切の試作か、見込みの低い所にある。読み手を足すと誤答になりやすい。
- 取りこぼしの大きいのは、木の溜めの輪 (R2-1、LCGWASTE)、共有の記録の輪 (R2-2)、再スタートで失う木の知識 (R2-4)。
- 案: 長さで分けた 4 段の溜め (K1〜K4)、節ごとの `scope` の印 (`Global`・`Below(U)`・`Sym`・`Local`)、
  理由つきの含意の伝播と (使った数+1)/LBD での見張りの選び方、追記だけの列と区切りでの取り込み、`Global` だけを定式化に返す道。
- 段取り: 段 0 (印だけ、数えるだけ) → 0b (既定は切の試作の穴を塞ぐ) → 1 (K2、SCCEQ のグラフを土台) → 2 (K3) → 3 (K4) → 4 (定式化に返す)。
