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

`run_over.py` で、今の版 (直しを入れたもの) で同じ条件で回し直し、越えた段の印 (`MIP: WARNING: OVERRUN ... marks`) を取る。結果は後で足す。
