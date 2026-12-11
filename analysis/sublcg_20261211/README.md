# SUBLCG: RINS・RENS・ALNS のサブ MIP の前段に LCG を置く試作 (2026-12-11、FK7C)

親 HEAD5 の依頼 (利用者の承認済み)。印は `ENOMOTO_MIP_SUBLCG` (既定は切)。コードは `src/mip/sublcg.rs`、呼び所は
`src/mip/heuristics.rs` の `solve_submip_problem`。

今の RINS・RENS・ALNS は、変数の一部を固定してサブ MIP (LP の分枝限定) で解く。実行不能・時間切れなら近傍ごと捨てるので、
どの固定が悪かったかは分からない。前段では固定を「仮定」として LCG に与え、矛盾したら矛盾の核の固定だけを外して直す。

## 1. 段 0: 今の作りの読み

### 1.1 サブ MIP の中の LCG

サブ MIP の中では、LCG の系統はどれも動いていない。

| 系統 | 止めている所 |
|---|---|
| PRELCG (前処理の LCG) | `mod.rs` の `prelcg::begin(... outer_solve(&params) ...)`。`outer_solve` は `!params.submip && !compsplit::in_child()`。木への持ち越し (`hy_lcg_ensure`) も `!self.params.submip && pool_tid == 0` |
| LCGTHREAD | `lcgt_active` が `threads > 1 && !params.submip && pool_tid == 0 && snap.is_none() && watch.is_none()`。サブ MIP は `submip_base` で `threads: 1` なので二重に止まる |
| LCGBANK・ROOTLCG・LCGNODE・LCGGAP | どれも `hy_metrics_on()` を通る (`pool_tid == 0 && !params.submip && snap.is_none()`) |
| LCG2 (`lcg2_root`) | `self.params.submip` なら戻る |
| HYBRID の腕・CORE・TREEGIVE | `!self.params.submip` |

- 木の衝突解析 (`lit_conflicts`) は、サブ MIP の中でも動く。
- `prelcg.rs:80` は `Z` (再スタートの後も前処理の LCG を回す) の説明で、「compsplit の子・submip では回さない」とある。

### 1.2 RINS・RENS・ALNS の呼び所と固定の作り方

どれも最後は `solve_submip_problem(sub, node_limit, cutoff)` (`heuristics.rs`) を通る。
`sub` は元の問題の写し (`p.clone()`) で、固定は列の境界 (lo = up、または締めた範囲) で表す。列の並びは元の問題と同じ。

- RINS (`rins_inner`)
  - 暫定解 (なければ参照解) と今の LP 解が一致する整数列を固定する。
  - 一致が 5 割に届かなければ、差の小さい列から足して伝播する (`propagated_fixings`)。
  - 道は別に 2 つある: `SUBMIP_HIGHS` の `i` の `rins_highs`、`SUBFIX` のダイブ。
- RENS
  - 既定の `rens_old`: LP 値が整数の列を固定し、分数の列は [floor, ceil] に締める。
  - ダイブ式 (`rens_dive` → `dive_neighbourhood`): 目標の固定率まで締めた境界を使う。
  - 暫定解がない根や入れ子のときは、固定率を変えてやり直す。
- ALNS (既定は ALNS-CP、`alns_cp_run`)
  - 緩める列を近傍の腕 (rins・random・graph など) で選ぶ。
  - 残りの自由な整数列を暫定解の値に固定する。
- 並列のサブ MIP
  - `parallel_submips` なら `solve_submip_problem_body` の中で別スレッドに出し、受け取りは `join_submips`・`take_submip`。
  - 前段は出す前に呼び手のスレッドで回すので、この道でも同じに効く。

### 1.3 LCG の口

- 仮定つきの探索: `Engine::solve_under(p, logic, prm, host, assum)` → `Under`
  - `Sat(x)`
  - `Unsat { core, cutoff }`: core は仮定の部分集合。空なら仮定によらず閉じた。
  - `Budget`
  - `Cube`
- 仮定は根の直後の決定として置く。学んだ節は仮定の決定を文字に含むので、大域的に正しいまま
  (= 取り決めの「仮定の否定 ∨ 学んだ節」の形)。
- 木の側の包み `Solver::lcg_engine_run_under` がする受け渡し:
  - 解を `try_incumbent` に渡す。
  - 学んだ節を `mark_lcg` の印付きで木の衝突の溜めに入れる。

## 2. 作り (今の版)

`solve_submip_problem` の入口で、次の条件を全部満たすとき前段を回す (`Solver::sublcg_front`)。

- 外側の求解である。
- 元の目的のサブ MIP である (`cutoff` が `None`)。
- 列の数が元と同じ。
- 呼び手 (`heur_label`) が RINS・RENS・ALNS のどれか。

手順:

1. 仮定を作る。外側の大域の境界より締めた整数列の境界を文字 (x_j ≥ lo、x_j ≤ up) にする。
2. 探索役を用意する。外側の根の定義域から作り (`lcg_root_engine`)、求解 (スレッド) ごとに 1 つ持ち続ける。
   学んだ節・活動度は呼び出しをまたいで残る。
3. `lcg_engine_run_under` で仮定つきで探し、答えで分ける。
   - `Sat`: 解は受け入れの道に渡し済み。サブ MIP は良くなった打ち切り値でそのまま回す (`s` を付けると回さない)。
   - `Unsat` で core が空: 仮定によらず打ち切り値より良い解はない。サブ MIP は解かない。
   - `Unsat` で core が空でない: core の列の仮定を全部外し (その列はサブ MIP でも大域の境界に戻す)、残りの仮定で探し直す。
   - `Budget`: 直した近傍をサブ MIP に渡す。
4. サブ MIP に渡す前に、この回に学んだ節を使う。
   - 近傍の境界の上で単位伝播して締める。
   - まだ満たされていない 0-1 列だけの節は行にして足す (`HEURCL` の `s` と同じ形)。
   - 節が全部の文字で破れるなら、近傍に良い解はないので解かない。
5. 手間の枠 (手間 = `crate::ticks::total`)
   - 枠 = (前段の成功 + 1)/(前段の回数 + 2) × サブ MIP 1 本の手間の平均。
     - 成功は、解が出た・近傍が空と分かったこと。
     - サブ MIP をまだ測っていなければ、今のサブ MIP の時間の上限を手間にしたものと、この求解がここまでに使った手間の小さい方を使う
       (前の版は時間の上限だけで、0.7 秒で解ける fuzz の問題で最初の RINS の前段に 3.9 秒を使っていた)。
   - 決め打ちの比は置かない。
   - 前段の間は LCG のふだん数えない手間 (衝突解析・説明など) も数える (`lcg_extra_guard`、PRELCG の `w` と同じ)。
     数えないと、手間が壁時計の 1/30 ほどに見えた (neos-1456979 の RENS: 1.1e9 手間で 32 秒)。
   - 壁時計の期限は枠の秒の 10 倍の安全網にする。

文字 (`ENOMOTO_MIP_SUBLCG`):

| 文字 | 意味 |
|---|---|
| `1` | `rna` と同じ |
| `r` | RINS |
| `n` | RENS |
| `a` | ALNS (ALNS-CP を含む) |
| `s` | 前段で解が出たらサブ MIP を解かない |

数え: 試作を付けた回は、外側の求解の終わりに腕ごとの `SUBLCG summary` の行 (全スレッドの和) を標準エラーに出す。

| 項目 | 意味 |
|---|---|
| calls | 前段の回数 |
| no-assumption | 仮定がなく飛ばした |
| sat | 前段で解が出た |
| repaired | 修理で救った (固定を外した後に解) |
| empty | 近傍が空 |
| passed | サブ MIP に渡した |
| repairs | 修理の回数 |
| unfixed | 外した固定の列の数 |
| tightened | 渡した締め |
| rows | 渡した行 |
| kticks | 千手間 |
| sub-found | 渡したサブ MIP が解を出した |
| ms | 前段の壁時計 |

## 3. 節の通り道の取り決め (HEAD5、EwwjY・HEQ1 と共通) との関係

- 正しさの札: 前段の節は仮定つきの探索で学ぶので、どれも「仮定の否定 ∨ 学んだ節」の形で Global。
  打ち切り値に頼ったものは Below(U) で、今の LCG の節と同じ扱い。
- 出どころの印 `heur`・受け渡しの 1 本の道・効きの数え: 口の形は EwwjY が決めて知らせる。それに合わせて付け替える
  (今は `lcg_engine_run_under` の `mark_lcg` のまま)。

## 4. 確かめ

- `check_default` (analysis/protoscreen_20261124/check_default.py、1T): 6 問とも基準と一致した。既定は切なので道筋は変わらない。
- fuzz 一式 (`fuzz.sh`、本当の 1T・4T、比べ先は highspy 1.16.1、結果は `fuzz.out`)
  - 誤答は 0。REFBAD は 1 件 (tiny の種 134。HiGHS 1.16.1 が実行不能と答え、当方は最適 −28.59 で、既知の HiGHS 側の誤り)。
  - `cargo test` (SUBLCG=1) は 517 本通った。
  - ただし一式の問題は小さく、根で解けてサブ MIP が回らないので、前段は一度も動かなかった (`SUBLCG summary` の行は 0)。
- 前段が動く大きさの fuzz (`fuzz_sublcg.py`、40〜90 列の多次元ナップサック・被覆・等式、1000 問、結果は `fuzz2.out`)
  - 誤答は 1T・4T とも 0 (REFBAD 0)。
  - 前段の数え (1T、全問の和):

    | 腕 | 回数 | 解 | 修理で救った | 近傍が空 | 修理 | 外した列 | 渡した行 | 渡したサブ MIP が解 |
    |---|---|---|---|---|---|---|---|---|
    | RINS | 641 | 457 | 0 | 3 | 65 | 833 | 7 | 48 |
    | RENS | 935 | 209 | 212 | 3 | 803 | 15807 | 91 | 137 |
    | ALNS | 826 | 477 | 2 | 0 | 51 | 1156 | 29 | 45 |

  - 4T も同じ程度に動いた (RENS の修理で救った 196、近傍が空 11 など)。
- 決定性: `check_default` の 6 問を `ENOMOTO_MIP_SUBLCG=1` で 2 回解き、状態・ノード数・目的値が全部同じ (1T)。
- 手元の試し (1T、60 秒、種 1、`ENOMOTO_MIP_SUBLCG=1`、手間の数えを直す前の版):
  - neos-1456979: RENS で修理 6 回 (外した固定 3929 列)。ALNS は 54 回。
  - mas74: 前段で解が出たのは RINS 1・RENS 1・ALNS 4 回で、60 秒で 11801.19 に着いた (既定は 11857.37)。
  - どちらも 1 回だけの試しで、比べの結論ではない。

## core の穴の確かめ (EwwjY の LCGPRIMAL の件、12/11)

探索役が tainted (LP で確かめられない葉をノードの中だけで正しい節で諦めた) のとき、`solve_under` の `Unsat { core }` はその節に頼った解析から出ることがある、という知らせを受けて確かめた。

- 木に渡す節 (`out.learned`): lcg.rs の側で `!tainted` のときだけ出るので、正しい。`unit_propagate` で「近傍に節を満たす点がない」とする判定も、この節だけを使うので正しい。
- core を節として外に出す所: ない (core は固定を外す列を選ぶのにだけ使う)。
- 穴になりうる所:
  - (a) core が空 → `Infeasible` を返してサブ MIP を省く所。
  - (b) core の列の固定を外す修理 (tainted なら core は根拠が弱く、外す列の選び方が悪くなるだけ)。
- 答えの正しさへの響き: ない。前段は `cutoff.is_none()` で、ラベルが RINS/RENS/ALNS の呼び出しにしか入らない。目的値の二分探索 (`proven` で下界を上げる) は cutoff 付きなので通らない。(a) で誤ると、良い解を持つ近傍を省く・固定率などの適応と統計 (`empty`) がずれる、だけ。
- 直し: tainted なら `Unsat` を `Budget` として扱う (EwwjY の `lcgprimal::untaint` と同じ形)。計測 (build 0f9384df0) の途中なので、ソースは計測の後に直す。
