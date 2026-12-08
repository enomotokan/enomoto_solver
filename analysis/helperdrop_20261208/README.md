# 補助スレッドを確実に止める: Drop、一時停止の前の止め、子の求解の守りを 1 か所に (親 HEAD5 の依頼、12-08。analysis/unify_20261208 の 7 節の 1)

analysis/unify_20261208 の 5 節で挙げた「止めを明示の呼び出しに頼る型」を直した。既定の道筋は変えていない (check_default 全部一致)。

発端は analysis/clsimp_20261207 の 6 節の漏れ。成分に分けた子の求解で、PRECHAIN の作業スレッドが止まらずに 279 本たまった。
これは子で立てないようにして直したが、同じ型が別の所にも残っていた。

## 1. 変えたこと

| 所 | 前 | 後 |
|---|---|---|
| `prechain::Chain` (prechain.rs) | 止めて待つのは明示の `finish` だけ。置き場 (スレッドローカルの `CUR`) を上書きしたときや、求解が途中で戻ったときは、作業スレッドが期限 (時間の上限がなければ 2^30 秒) まで回り続けた | `Drop` で止めの合図を出して待つ (`stop_join`)。`finish` はそれを呼んでから要約を出す。`finish` の後は空なので何もしない |
| `tpre::PtJob` (tpre.rs、試作 TPRE の `t`) | `Drop` は止めの合図 (門と PDLP) を出すだけで、待たなかった | スレッドの手を持たせ、`Drop` で待つ。手伝いのスレッドは門が止まると `ticks::over()` で抜け、PDLP のスレッドは止めの合図で残りの点を `Failed` にして抜ける |
| `sideflow::SideFlow` (sideflow.rs、試作 HYBRID の `e`) | `Drop` がなく、`finish` を通らずに捨てると、FJ のスレッドと時分けのスレッドが残った | `finish` を通らずに捨てられたときだけ、止めの合図と終わりの知らせ (`Msg::Quit`) を送って待つ。知らせを送れないときは FJ のスレッドを待たない (待つと止まりうる)。時間の上限を過ぎて `finish` が待たずに手放す既定の道は、そのまま |
| `Solver` の補助スレッド (solver.rs) | 既存の `Drop` は、試作 TICKS `j` の門を止めることと、試作 PAR4ROLE の手伝いに止めの合図を出すこと (待たない) だけだった。FJ・解探し・別スレッドのサブ MIP・LCG の専用スレッドは、明示の呼び出しでしか止まらなかった | `stop_helper_threads` を足し、`Drop` から呼ぶ。中身は次のとおり。いつもの終わり方ではどれも受け取り済みなので、何もしない。<br>・FJ の門を止め、FJ のスレッドに止めの合図を出して待つ<br>・解探しのスレッドに止めの合図を出して待つ<br>・par4 の手伝いを止めて待つ<br>・別スレッドのサブ MIP に `abort_now` を送り、一時停止の受け渡し (`ResumeParent`) を捨ててから待つ (捨てると子の `pause` が `None` を返して止まる)<br>・LCG の専用スレッドの手 (`Handle`、もとから止めて待つ `Drop` がある) を捨てる |
| 一時停止 `resume_pause` (solver.rs) | 一時停止の間 (呼び手が継続か止めを決めるまで。戻らないこともある) も、補助スレッドは回り続けた | 合図を待つ前に `quiesce_helper_threads` を呼ぶ。FJ と別スレッドのサブ MIP は、いつもの受け取り (`join_fj_thread`・`join_submips(0)`) を通して解を受け取り、残りを `stop_helper_threads` で止める。木の中では普通どれも残っていないので、何もしない |
| 子の求解の守り (mod.rs) | `!params.submip && params.restarts == 0 && !compsplit::in_child()` などの形が 18 か所に散っていた。TPRE の起動 (`pt_job`・`tpre_job`) には `in_child` の条件がなかった | `outer_solve(&params)` (外側の求解: サブ MIP でも子でもない) と `outer_first(&params)` (その最初の求解) の 2 つの判定にまとめ、18 か所を置き換えた (意味は同じ)。TPRE の起動もこれで守る |

- mod.rs の `comp` (成分の子かどうかを見る 1 か所) と、solver.rs・scceq.rs に残る `in_child` の 6 か所は、補助スレッドを立てる所ではない (一時停止の受け渡し・時間の数え方・SCCEQ の中身)。そのため置き換えていない。
- TPRE の起動に守りを足しても、既定の道は変わらない。TPRE は既定で切で、子は `threads: 1` (compsplit.rs:464) なので、`threads >= 2` の条件でもともと立たないため。
- 試作 TPRE の `T` (比べ用、再現しない) では、前処理の終わりに `PtJob` を捨てるとき、手伝いのスレッドの今の 1 区切り (Local-MIP の `ENOMOTO_T_MIP_TPRE_LMIP_STEPS` 手まで) を待つようになった。

## 2. 確かめ

- cargo test: 475 件通る。
- check_default (`analysis/protoscreen_20261124/check_default.py`): 全部一致。
- 本当の 1T・4T の fuzz (`fuzz_thr.sh`。analysis/fuzzthreads_20261207/fuzz_default.sh の 15 本を写し、各本を `thrend.py` で回す): `fuzz_thr.out`。
  - `thrend.py` は、`Model.solve` の後ごとにプロセスのスレッド数 (`/proc/self/task`) を数える。終わりに `THREADS-END` を出す: 最初の求解の後 `base`、最大 `max`、最後の求解の後 `last`、2 秒待った後 `end`。
  - 補助スレッドが漏れると、求解のたびに数が増え、`max`・`end` が `base` より大きくなる。

| 台本 | 1T: 結果 | 1T: 求解 | 1T: base / max / last / end | 4T: 結果 | 4T: base / max / last / end |
|---|---|---|---|---|---|
| fuzz_tiny | bad 0 | 400 | 7 / 10 / 6 / 5 | bad 0 | 12 / 13 / 7 / 5 |
| fuzz_highs | bad 0 | 300 | 6 / 8 / 6 / 6 | bad 0 | 11 / 16 / 12 / 10 |
| fuzz_objint | bad 0 | 1000 | 6 / 7 / 6 / 5 | bad 0 | 16 / 16 / 10 / 9 |
| fuzz_slack | mismatches 0 | 1000 | 6 / 8 / 6 / 5 | mismatches 0 | 9 / 19 / 12 / 9 |
| fuzz_tiny2 | bad 0 | 400 | 8 / 8 / 6 / 5 | bad 0 | 9 / 14 / 5 / 5 |
| fuzz_objint2 | bad 0 | 1000 | 4 / 7 / 5 / 5 | bad 0 | 9 / 17 / 12 / 9 |
| fuzz_slack2 | mismatches 0 | 1000 | 6 / 8 / 6 / 5 | mismatches 0 | 10 / 17 / 11 / 9 |
| fuzz_bigbound | bad 0 | 2000 | 5 / 8 / 7 / 6 | bad 0 | 14 / 19 / 13 / 11 |
| fuzz_rcbig | bad 0 | 1000 | 6 / 7 / 5 / 5 | bad 0 | 12 / 13 / 8 / 5 |
| fuzz_clique | bad 0 | 500 | 6 / 8 / 7 / 6 | bad 0 | 12 / 16 / 11 / 10 |
| fuzz_fixed_charge | bad 0 | 500 | 7 / 7 / 6 / 5 | bad 0 | 10 / 17 / 12 / 9 |
| fuzz_genlazy | bad 0 | 500 | 6 / 8 / 6 / 6 | bad 0 | 9 / 16 / 12 / 10 |
| fuzz_symmetric | bad 0 | 200 | 6 / 8 / 7 / 6 | bad 0 | 6 / 14 / 6 / 5 |
| fuzz_components | bad 0 | 200 | 5 / 8 / 7 / 6 | bad 0 | 12 / 14 / 12 / 10 |
| fuzz_mcf | bad 0 | 200 | 6 / 8 / 7 / 6 | bad 0 | 12 / 16 / 11 / 10 |

- 30 本 (15 本 × 1T・4T) すべてで誤答 0。THREADS-SEEN は頼んだスレッド数と合う (`seen` が 1T は `{1: …}`、4T は `{4: …}`)。
- スレッド数は求解を重ねても増えない。1T は最大 10、終わり 5〜6。4T は最大 19、終わり 5〜11。
  - 本数は、主のスレッドと Python の分、rayon の大域のプール、同時実行の負けた側の短い残りなどを含む。漏れがあれば、200〜2000 回の求解で数百本に増える (PRECHAIN の漏れでは 279 本)。
  - とくに見るよう頼まれた fuzz_components・fuzz_genlazy は、1T で最大 8 / 終わり 6、4T で最大 14〜16 / 終わり 10。
- 直しの前のビルドで同じ数え方をした比べはしていない。既定の道では、もとから漏れは見つかっていなかった (analysis/clsimp_20261207 の漏れは試作 PRELCG=A のもの)。
