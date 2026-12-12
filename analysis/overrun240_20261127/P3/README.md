# 研磨の基底の引き継ぎ `ENOMOTO_MIP_POLISH_REUSE=b` の P の計測 (2026-11-29、利用者の承認・親の依頼)

- 試作: `ENOMOTO_MIP_POLISH_REUSE=b`。中身は ../README.md の 16 節。
- 見るもの: 木の探索と返す値に害が出ないか。比べる相手は、同じスレッドの数の今の既定 (15 節)。
- 大きさ: P = MIPLIB の 58 問 × 種 1〜3 × {既定, B} × {2, 4 スレッド}、60 秒。計 696 回 (1 スレッドは裏の研磨がなく変わらない)。
- 分担 (shards.json、`plan.py 4`): 4 分担で、各 174 回。見積りは各 1.4 時間。
- 版: f562ca5d6 (62e1aea2a を含む。RESTORE_MAP=b・HL2_D2=r が既定で、check_default の基準が変わった版)。

## 回し方 (分担 K)

ほかの仕事と同じ入れ物で回すときは、計測専用の worktree を作る。`pip install -e .` は入れ物の enomoto_solver をその worktree に向けるので、同じ入れ物で別の計測やビルドを同時にしない。

```bash
cd /home/user/enomoto_solver
git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_reusep FETCH_HEAD
cd /home/user/es_reusep
git diff --stat f562ca5d6 HEAD -- src python Cargo.toml Cargo.lock pyproject.toml   # 空なら次へ。空でなければ: git checkout f562ca5d6 -- src python Cargo.toml Cargo.lock pyproject.toml
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache
pip install -e .
python -c "import highspy" || pip install highspy==1.15.1
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」(mik-250-20-75-4 は 5065、markshare_4_0 は 255209)
python analysis/overrun240_20261127/P3/run.py K                # → analysis/overrun240_20261127/P3/res_sK.jsonl (worktree の中)
```

- 2 時間の上限で止まったら、同じコマンドで回し直す。setsid・nohup は使わない。計測の途中でビルドし直さない。
- 結果は、区切りごとに本体のチェックアウトへ写して commit し、取り込んでから push する。

## 集計

`python analysis/overrun240_20261127/P3/summ.py` (`--perprob` で、問題単位の比も出す)。
