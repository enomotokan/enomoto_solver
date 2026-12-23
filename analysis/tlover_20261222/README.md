# 時間の上限の超過の直し (2026-12-22、HEAD5 の依頼)

PRBEXT の前処理の洗い出し (analysis/prbext_pre_20261222、1T・120 秒) で、上限を越えて返った 2 問を調べた。

## 1. neos-4322846-ryton (120 秒に対し def 178.4 秒、p0 219.8 秒)

- ログ (`ENOMOTO_MIP_LOG=1`) では、前処理が始まる前 (`MIP: presolve (depth 0): not started (past the presolve deadline ...)`) に時間を使い切っていた。
- gdb で 8 秒ごとにスタックを採った (`samp.sh`)。3〜179 秒の 23 回すべてが `fold::solve_folded_any` → `fold::try_fold_with` の中だった。
  - 中身は、整数の組を 1 組ずつ TU で確かめる繰り返し。各組の中で、触れる成分の列を全部集めて `tu::tu_cols_f64` で確かめ直している。
- `ENOMOTO_T_FOLD_PROF=1` の時刻: 組の準備 (`mip batch`) までは 0.36 秒。その後の 1 周目の繰り返しだけで 176 秒かかった。
- 原因: `try_fold_with` は、判定の時間の上限 `opts.max_secs` (既定 30 秒と求解の残りの小さい方) を周 (`pass`) の始めにしか見ていなかった。
  そのため、1 周目の中では上限を越えても止まらなかった。

### 直し (src/mip/fold.rs)

- 周の中の組ごとの繰り返しの始めで `t0.elapsed() > opts.max_secs` を見て、越えたら `None` (畳まない) を返す。
- 越えない問題の道筋は前と同じ (足したのは、越えたときだけ働く確かめ)。
- 1 周目で越えた場合は、前も 2 周目の始めの確かめで `None` になっていた。なので結果は同じで、返るのが早くなるだけ。
- 時計は、この関数の既存の確かめと同じ壁時計 (`t0`・`opts.max_secs`)。

### 確かめ

- ryton 1T・120 秒: 176.1 秒 → 120.1 秒。根の LP まで進み、下界 0.4198 を返す (前は下界 -inf)。
- check_default: 全部一致 (`check_default.out`)。
- fuzz 一式 (`analysis/fuzzthreads_20261207/fuzz_default.sh`): 1T・4T とも 15 本すべて rc=0・bad 0・mismatches 0 (`fuzz_t1.out`・`fuzz_t4.out`)。
- cargo test は push_checked が回す (1T 全部・4T の mip::)。

## 2. neos-4260495-otere (120 秒に対し 120.6〜121.3 秒)

- 超過は 0.7〜1.3 秒で、2 秒の線より下。
- ログでは、時間の上限で止まった後に、畳んだ問題の解を元の問題に戻す処理 (`MIP_FOLD: lift 0.723s`) がほぼ全部を占める。
- 戻さないと解を返せないので、直さない。

## 3. 手元の記録の超過の洗い出し (上限を max(2 秒, 2%) より越えた回)

対象は 12-15 以降の記録の、当方の回 (状態 `time_limit`)。
- HiGHS の回 (`Time limit reached`) と、subrootcmp の部分問題の上限 (記録の `tl` が部分問題の秒) は除いた。
- ns1760995 (structheur、PRBEXT の前処理) は HJZ2 が直しているので除いた。

`run_over.py` で、7507a8ef0e (1 の直しを入れた版) を使い、同じ条件 (スレッド数・上限・種 1) で回し直した (`res_over.jsonl`)。
越えたときは段の印 (`MIP: WARNING: OVERRUN ... marks`) が残る。

| 問題 | T | 上限 | 記録の秒 (記録、版) | 回し直しの秒 |
|---|---|---|---|---|
| nw04 | 4 | 60 | 64.2 (nodesepcap res_p58_t4、366348f6) | 37.0 (最適) |
| neos-3555904-turama | 4 | 60 | 62.3 (rlppearly res_p58、dev2) | 60.1 |
| neos-848589 | 4 | 60 | 64.8 (structheur faclns の試作の腕) | **63.4** |
| satellites4-25 | 4 | 600 | 627.5 (clqtab res_s2、3c1e13d82) | 600.2 |
| neos-872648 | 1 | 600 | 646.0 (coll2017 res_s3、v0.2.1) | 600.2 |
| neos-4972461-bolong | 4 | 600 | 666.7 (coll2017 res_s6、v0.2.1) | 600.1 |
| neos-4976951-bunnoo | 4 | 600 | 717.2 (coll2017 res_s7、v0.2.1) | 600.5 |
| neos-4972437-bojana | 4 | 600 | 628.0 (coll2017 res_s8、v0.2.1) | 600.2 |
| neos-5049753-cuanza | 1 | 600 | 657.7 (rel240e res_s1、v0.2.1) | 600.1 |
| neos-5049753-cuanza | 4 | 600 | 627.7 (rel240e res_s1、v0.2.1) | 600.4 |
| buildingenergy | 1 | 600 | 625.6 (rel240e res_s2、v0.2.1) | 600.1 |
| buildingenergy | 4 | 600 | 644.4 (rel240e res_s2、v0.2.1) | 600.5 |
| snp-02-004-104 | 4 | 600 | 615.3 (rel240e res_s4、v0.2.1) | 600.8 |
| thor50dday | 1 | 600 | 622.0 (rel240e res_s5、v0.2.1) | 600.1 |
| s100 | 4 | 600 | 653.2 (rel240e res_s5、1f2b738e2) | 600.9 |
| dano3_5 | 1 | 600 | 614.0 (rel240e res_s5、v0.2.1) | 600.0 |

- 段ごとに分けると:
  - 前処理の前の畳み込みの判定: ryton (1 の直しで消えた)。
  - 前処理の PRBEXT: ns1760995 (HJZ2 の担当)。
  - 根の後に PRECHAIN のスレッドを止めて待つ所: neos-848589 (4 節で直した)。
  - ほかの 15 回: 今の版では越えない (どれも上限 + 1 秒以内)。v0.2.1 の 11 回は、その後の直し (s100_overrun_20261219 ほか) で消えたと読める。
    記録には段の印がないので、どの段で越えていたかは分からない。
- 1 回ずつなので、台の負荷による揺れは見ていない。

## 4. neos-848589 4T・60 秒 (今の版で 63.1〜63.4 秒)

- 段の印: `root_end 60.25, chain_first 62.53, finish start 63.11`。根のカットのループは期限で止まった (内側の時計 45.56 秒 = 外側 60.0 秒。
  前の 14.5 秒は畳み込みの判定)。
- その後の 3 秒は、主のスレッドの `prechain::Chain::stop_join` (`join_fj_thread` から)。期限の直後に gdb でスタックを採った:
  - 主は `stop_join` で待っている。
  - PRECHAIN の Local-MIP の 2 本は、`lift_sweep` (localmip.rs の `while s.lift_sweep(..)` の掃引) と、`ContLp::polish` → `simplex_eval` の LP にいる
    (行の表つきの別ビルド `target_dbg` で行まで見た)。
- 原因: Local-MIP の手の繰り返しは、止めの合図と時間を 16 手ごとにしか見ない。この問題 (55 万列) は 1 手が重い
  (実行可能になるたびに掃引と、整数を固定した LP の磨き)。そのため、合図の後も最大 15 手ぶん回る。
  磨きの LP は、渡される期限が区切りの終わりで、止めの合図を見ない。
- 止めの合図をそのまま毎手見る形にはしない。根のカットのループの終わりなど、期限の前にも止めて待つので、期限に当たらない回の道筋が変わるため。

### 直し (src/mip/prechain.rs・localmip.rs・localmip/contlp.rs)

- 連鎖に、求解の期限 (`start` の時点の `t0 + tl`、`SOLVE_DL`) と、期限の後に止めた印 `late` を持たせる。
- `stop_join` は、求解の期限を過ぎていれば `late` を立ててから止めの合図を出す。期限の前に止めるときは立てない。
- worker は `late` を止める合図 (`cancel::with_halt`) にして走る。LP の反復の確かめ (`halted`) がこれを見る。
- Local-MIP は、PRECHAIN の worker の中 (`HALT_STEP`) だけ、手ごとに `halted()` を見て止まる。磨きも `halted()` なら LP を作らない。
- `late` は期限の後にしか立たない。なので期限に当たらない回の道筋は前と同じ。
  - 止める合図を置いただけで道筋が変わる所 (合図の有無で分ける所) がないことは、`inherit().flag()` の使い方で確かめた (どれも合図を渡すだけ)。

### 確かめ

- neos-848589 4T・60 秒: 63.1〜63.4 秒 → 60.6・60.7 秒 (2 回)。
- check_default: 全部一致 (`check_default2.out`)。
- fuzz 一式: 1T・4T とも 15 本すべて rc=0・bad 0・mismatches 0 (`fuzz2_t1.out`・`fuzz2_t4.out`)。
- cargo test は push_checked が回す (1T 全部・4T の mip::)。
