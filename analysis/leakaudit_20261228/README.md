# leakaudit: 求解をまたいで残る控えの漏れの洗い出し (2026-12-28、HEAD5 の依頼 2・3、Gkoa)

発端は analysis/dwleak_20261228。プロービングの使い回しの控え `PRB_LAST` (prelcg.rs) が行を見ずに、列生成の価格付けの小 MIP (列は同じで、行・目的が違う) へ
前の問題の衝突の組を渡し、誤答になった。直しは HEAD5 の `PrbLastScope` (1f6d22d233)。

ここでは同じ型の漏れを洗い出す。対象は前処理・プロービング・カット・LCG・LP の `thread_local!` と、求解ごとに分けた控え (solve_id)。
見たのは、それらがサブ MIP・部品の求解・価格付け・再スタートに、行や目的の違いを見ずに渡るかどうか。

## 1. やり方

- 読んだ版: 先端 ec63125bf9 (直しの前。worktree es_audit)。
- 範囲を 3 つに分けて読ませた (読むだけ)。A は mod.rs・solver.rs、B は前処理・プロービング・対称性、C はカット・LCG・解探し・LP。
- 要の主張は自分でもコードで確かめた (下の「確かめ」)。
- 公開版 0.3.8 (main の c46aa99223、worktree es_038) は、PRB_LAST・PROBREP_LAST の道を別に読ませた。
- 試験 `leaktest.rs` を作った。内容は 4 節。本体は src/mip/leaktest.rs に入れる案で、push はまだしていない。

## 2. 前提として確かめた仕組み

- 主の始めの片付け (`solve_problem` の `outer = !submip && !sub_outer && restarts == 0` の枠、mod.rs:4389-4448) は、次の求解では走らない。
  - サブ MIP、価格付け (`solve_exact_isolated`、`submip_base` で submip=true)、再スタートの子、sub_outer の子。
  - compsplit の子は submip=false・restarts=0 なので走る。
- `solvestate::begin` (外の最初の求解だけ) も、入れ子では走らない。
- `solve_id` の欄 (`Slots`・`Val`・`PerSolve`) は一番外の `solve_mip` だけが番号を振る。入れ子は親の欄を共有するので、入れ子に対しては thread_local と同じで、隔離にならない。
- `EstimateGuard` (mod.rs:10904) で外して戻すのは objub の 2 か所だけ。
- そのため入れ子の求解は外の控えを読み、外の求解は入れ子が残した控えを読む。
- 守りの形は 3 つある。
  - 鍵を中身にする (`hnf::TABLES` の行・目的・前提の指紋、`fresh_key`、`ENUM_MEMO` の行のハッシュ)。
  - 使う所で検算する (`is_feasible`、`warm_lu_matches`)。
  - 入口で外して出口で戻す。
  - 漏れは、どれも「列の数・形・番号だけを鍵にして、行・目的を見ない」ものだった。

## 3. 一覧 (危ない・要確認だけ。安全なもの・統計だけのものの名前は 5 節)

| 控え | file:line (ec63125bf9) | 既定 | 渡る先 | 判定と道筋 |
|---|---|---|---|---|
| `PRB_LAST` | prelcg.rs:2777 | **入** | 価格付け・サブ MIP の前処理の `probe_replace` | **危ない (誤答、直し済み)**。照合は列の状態だけ (`premarg_restricts`: n・整数の印が同じで境界が狭まっただけ)。行・目的は見ない |
| `SAFEBD_SINK` | simplex/mip_lp.rs:348 | **入** | 根の LP を解く窓 (solver.rs:20689〜20770) の中で、同じスレッドで止まった行の数が同じ別の LP | **要確認・低い**。鍵は行の数だけ。窓の中で解くのは同じ LP の写し (尺度つき・同時実行・前処理した LP) だけに見えるが、`rootlp3_solve`・`rootlp_presolve_solve` の中は読み切っていない。読み出しは `m == self.lp.num_rows()` で照らす |
| `cutconf::EXT` | cutconf.rs:729 | 切 (`ENOMOTO_MIP_CUTCONF`) | 再スタートの後・compsplit の次の子・次の一番外の求解 | **危ない**。消す所がない。照合は記録の位置 k と (列, 上限か, 値) だけ。前の問題の行を衝突解析の理由にして、証明のプールに妥当でない行を入れうる (cutconf.rs:759-767 → solver.rs:38782) |
| `mip_lp::NC_SRC` | simplex/mip_lp.rs:6629 | 切 (`ENOMOTO_MIP_NODECUT_LIVE`) | 同じスレッドの後の LP すべて (価格付けを含む) | **危ない**。None に戻す所がない。照合は打ち切り値のビットだけで、+inf どうしは一致する。前の Solver の打ち切り値の閉包で LP を `ObjectiveBound` で止めうる |
| `symdyn::REFL_GENS` | symdyn.rs:172 | 切 (`ENOMOTO_MIP_SYMREFL`) | compsplit の次の子 | **危ない**。反転が見つからないと上書きしない。`DynSym::new` は番号の範囲しか見ない |
| `liftspp::POOL` | liftspp.rs:539 | 切 (`LIFTSPP=c`) | compsplit の次の子 | **危ない**。前の子が木に入らずに終わると、写した行が次の子のカットプールに入る (solver.rs:19850) |
| `OBJSHAVE_CARRY` | solver.rs:7663 | 入 (読むのは DWBOUND が入のとき) | sub_outer の子 → 主の再スタートの子 | **要確認**。試作 `ENOMOTO_MIP_SUBOUTER` では、sub_outer の子が書いた下界を、主の再スタートの子が自分の下界として使いうる (solver.rs:11183 → 24329 で「最適」)。既定の道は見つけていない (sub_outer の子は別スレッド) |
| `RESTART_CUTS`・`RESTART_LITS` (・PC・MCF) | mod.rs:4205, 4197 | 入 | 再スタートの子の前処理の中のサブ MIP | **要確認 (構造の穴)**。写し直す塊 (mod.rs:6248-6412) が submip を見ない。既定でこの間にサブ MIP が走る道は見つけていない |
| `objub::FOUND` | objub.rs:103 | 切 (`OBJUB` の `p`) | 形が同じ別の問題 | **要確認**。鍵が [n, m, nnz] だけ |
| `linpre::CUTS` | linpre.rs:46 | 切 (LINPRE b) | 形が偶然同じ compsplit の子 | **要確認**。鍵が (n, m, nnz) だけ |
| `prelcg::learned_for_enum` (ST) | prelcg.rs:123 | 切 (PRELCG `X`) | n が同じサブ MIP の前処理の P | **要確認**。照らすのは n と obj_dep だけ。`X` は誤答で既定から外した経緯がある (prelcg.rs:125 の注記) |
| ORBITOPES・SYM_* | mod.rs:7758-7772 | 入 | compsplit の子の後 | **要確認・起こりにくい**。子を解いた後で try_solve が None を返すと、親が add_symmetry_rows を通らずに Solver を作る。None はほぼ子を解く前 |
| `DEPDROP_PROP`・`DEPDROP_AUX` | solver.rs:10311 | 既定では書かない | 同じ番号の成分の子 | **要確認 (試作の値のときだけ)** |

### 確かめ (自分でコードを読んだもの)

- `learned_for_enum` が `has('X')` のときだけ働くこと (prelcg.rs:127)。
- `cutconf::EXT` に消す所がなく、照合が (列, 上限か, 値) だけであること (cutconf.rs:729-768)。
- `SAFEBD_SINK` の鍵が行の数だけで、窓の中で `rootlp3_solve` などを呼ぶこと (solver.rs:20689-20770、mip_lp.rs:348-412)。
- 0.3.8 で、サブ MIP の前処理が既定で `pre_submip = false` になること。
  - 中身: `params.submip && !submip_highs('p')`、既定の `ENOMOTO_MIP_SUBMIP_HIGHS="-s"` で `submip_highs('p')` が真 (mod.rs:3990、15762-15775)。
  - そのためサブ MIP でも LCG のプロービング (PRB_LAST) を通る。

## 4. 試験 `leaktest.rs` (同じスレッドで、列が同じで行・目的だけ違う小問題を続けて解く)

- 問題: 0-1 列 10〜14 本。行は 2〜3 列の詰め込み (Σx ≤ 1) と係数つきのナップサックを混ぜ、目的は負の費用。
  A と B は、列と境界が同じで、行と目的が違う。
- 解き方: 同じスレッドで A → B の順に解く。B の答えを総当たりの最適値と比べ、食い違った組は B を新しいスレッドで解き直す。
- 入口は 3 つで、各 300 組 (入口ごとに種を変える)。
  - 0: `solve_exact_isolated` (価格付けの形)。
  - 1: `solve_problem` の submip (サブ MIP の形)。
  - 2: `solve_problem` の既定の params (一番外の形)。

| 版 | 入口 0 (価格付け) | 入口 1 (サブ MIP) | 入口 2 (一番外) |
|---|---|---|---|
| 先端 ec63125bf9 (直しの前) | 落ちた (数は未集計) | 落ちた (37 組以上) | 0 / 300 |
| 先端 1f6d22d233 (`PrbLastScope`) | **0 / 300** | **0 / 300** | 0 / 300 |
| 0.3.8 c46aa99223 | (入口なし) | **41 / 300** | 0 / 300 |

- ec63125bf9 の走は出力を 40 行で切ったので、入口 0・1 の正確な数は数えていない。出たのは入口 1 の 37 行で、入口 0 も FAILED だった。
- 誤りはどれも「最適」と答えて値が悪い。例: 0.3.8 の組 204 は、正しくは −27 のところを −16 と答えた。
- 食い違った組は、新しいスレッドで解き直すとすべて正しい。漏れ以外の誤りは混じっていない。
- 0.3.8 の写しは、入口 0 を除いた同じ試験 (es_038 で走らせた。0.3.8 の木には入れない)。

## 5. 0.3.8 で答えを変える道 (HEAD5 の依頼 3)

- **漏れは 0.3.8 の既定にもある**。サブ MIP から次のサブ MIP へ、前の問題の衝突の組が渡る (試験の入口 1 で 41 / 300)。
  - 例: LB・proximity・mutation のように行を足すサブ MIP の後の、RINS など。
- **主の答え (最適値・実行不能の証明・下界) を変える道は、読んだ範囲では見つかっていない**。
  - サブ MIP の Optimal・Infeasible は、既定では解探しの調整にしか使っていない (heuristics.rs:2633/3500/4020/4089/4169 ほか)。
  - サブ MIP の解は採る前に確かめる。
  - 証明に使うのは既定では切の OBJ_BISECT・nodepre だけ。
- 損は解の見落とし (サブ MIP が誤った「最適」で止まり、良い解を出さない) まで。
- 要確認の細い道が 2 本ある (どちらも試験はまだ)。
  - 道 A: VB01 のサブ MIP (heur_scip.rs:1133) が成果 0 で書いた PRB_LAST を、主の固定の後のかけ直しの probe (mod.rs:9393) が照らす。
    主の境界がサブ MIP の前処理後の境界の内側にあるときだけ通る。
  - 道 B: PRR の安全網の解き直し (mod.rs:3565) は `solve_problem_inner` を直に呼ぶので、消さずに前処理をやり直す。

## 6. 安全と判断したもの (名前と理由の要約)

- 中身を鍵にするか、検算するもの:
  - `hnf::TABLES`・`OBJ_LATS` (行・目的・前提の指紋)、`ENUM_MEMO`、`BIGMCYC_CL`・`STRUCTCUT_PAIRS` (RowsKey)、`symkeep::ST` (valid_idx で行も比べる)。
  - `FRESH_IN/OUT`・`SB_FRESH` (fresh_key)、`PRICE_KEY/CACHE` (全体で一意な番号)、`WARM_LU` (warm_lu_matches で検算)。
  - 開始解・前処理の解 (`START_SOL`・`FEAS_FJ_SOL`・`VBCLQ_E_SOL` ほか、`is_feasible` で照らす)。
- 主の始め・入口で消すか、外して戻すもの:
  - `PREMARG_DOM`、`PRBEXT_P_DONE`、`PRESOLVE_INFEAS`、`PROBE_EQUIV` (間に入れ子の求解がない)、`LAST_*` (求解ごとに消して直後に取る)。
  - `EXT_*` (1 回の求解の範囲)、compsplit・subcompact・subb などの印。
- 道筋・手間・速さだけに効くもの:
  - 基底・擬似費用 (`ROOT_BASIS`・`SUBMIP_PC` ほか)、`CLIQUE_*_FIRST`、`OBJSTEP_LAST`、solve_id の予算・スレッドの欄。
- 統計・ログ・時間計りだけのものは、読み手の報告にある名前の一覧のとおり (ticks.rs の 25 個、`*_STATS`・`PROF` など)。

## 7. 回帰試験として残したもの

- src/mip/leaktest.rs: 4 節の試験を各入口 100 組に絞ったもの (3 本で約 2 秒)。
- 先端 b776dce6e0 で 3 本とも通る。`ENOMOTO_T_MIP_PRBLAST_SCOPE=0` (直しを切る) では、入口 0・1 の 2 本が落ちる。
- HEAD5 の `pricing_does_not_reuse_the_last_probing` (決まった 2 問) とは重ならない。こちらは乱数の組を総当たりと比べる。
- `leaktest_tip.rs`・`leaktest_038.rs` は、300 組の確かめに使った写し。
- `leakdiag_038.patch`: 0.3.8 の写しに入れた診断 (公開版には入れない)。
  - 求解ごとに通し番号を振る (solve_problem_inner の入口)。
  - PRB_LAST を使い回したとき、書いたのが別の求解なら `LEAKREUSE reader_depth … writer_depth …` を出す。
  - 試験の入口 1 では、深さ 1 どうしの使い回しが多数出ることを確かめた。

## 8. 細い道 2 本の確かめ (0.3.8 の写しに診断を入れて P58 を流した)

- 写し: c46aa99223 に `leakdiag_038.patch` を当てたもの (worktree es_038)。中身は 7 節の診断。
- 流したもの: P58 (dwleak と同じ 58 問) を 1T と 4T、60 秒、種 1 で (`jobs_038.json` → `res_038.jsonl`、ログは `logs/d038_*`)。boot_id は 5b3f76a8-0e8d-4781-af2c-eeaf2e36f4c6。
- 集計の元: LEAKREUSE の行を (走、読み手の深さ、書き手の深さ) で並べたもの (`leakreuse.txt`、3246 行)。深さ 1 が主の求解、2 以上が入れ子。

| 読み手の深さ | 回数 | 書き手 |
|---|---|---|
| 1 (主の前処理) | **0** | — |
| 2 | 1745 | ほとんど深さ 1 (主)。mzzv42z だけ深さ 2 どうしが 1 T・4T で 1 回ずつ |
| 3〜7 | 1501 | 浅い側 (祖先とみられる)。mzzv42z だけ深さ 3 どうしが 1T 2 回・4T 3 回 |

- **道 A・B は P58 の 116 走で一度も起きなかった**。主の前処理 (深さ 1) が、別の求解の書いた控えを使った回は 0。
  - 道 A: VB01 のサブ MIP → 主のかけ直し。
  - 道 B: 安全網の解き直しが、前の木のサブ MIP の控えを使う。
- 使い回しのほとんどは、サブ MIP が主 (深さの浅い側) の書いた控えを使う向き。
  - サブ MIP は主の前処理の後の問題に固定・行を足したもので、行は主の行を含む。そのため組は成り立つ (正しい向き)。
  - 深さの比べだけでは祖先かどうかまでは確かめていない。
- 深さが同じ別の求解どうし (4 節の試験で誤りを出した形) は、mzzv42z の 8 回だけだった。
- 答えの確かめ: solu.json に値のある 84 走で、最適値と食い違う答え・最適値を越える下界・実行不能の誤りは 0 (解けたのは 58 走)。
- 結論:
  - 0.3.8 の漏れは、試験の形 (同じ深さのサブ MIP を続けて解く) では誤った最適を出す。
  - P58 の実際の走では、主の答えに届く道 (A・B) は通らなかった。
  - 深さが同じサブ MIP どうしの使い回しも、まれ (116 走で 8 回、1 問だけ)。
