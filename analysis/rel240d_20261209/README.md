# rel240d: 統合の一区切りで回す 240 問の比べ直し (準備、2026-12-09)

親 (HEAD5) の依頼。統合が一区切りついた時点で、今の既定を PyPI 0.2.1・HiGHS・SCIP と 240 問で比べ直す。
LCG を全部切った腕 (アブレーション) も並べる。**ここでは台本と分担表を用意し、全腕が動くことを短い試しで確かめただけ。本番はまだ回していない。**

## 1. 腕と条件

- 問題: MIPLIB 240 問 (`problems.json` = analysis/rel240c_20261204 のもの)。種 1、上限 600 秒、1T・4T。
- 腕 (`cfg.py`。名前が _t1 なら 1 スレッド、_t4 なら 4 スレッド):

| 腕 | 中身 | スレッド |
|---|---|---|
| `def` | BUILD の既定 (環境変数なし) | 1T・4T |
| `nolcg` | BUILD の既定から LCG 関係の印を全部切った形 (1.1 節) | 1T・4T |
| `v021` | PyPI の enomoto-solver 0.2.1 の既定。別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの (PyPI からは入れない。rel240c と同じ) | 1T・4T |
| `highs` | HiGHS 1.15.1 (highspy)。`run_miplib_benchmark.py --worker-highs`: threads、`mip_rel_gap = 0`、parallel は既定の choose | 1T・4T |
| `scip` | SCIP 10.0.2 (pyscipopt 6.3.0、SoPlex 同梱)。`--worker-scip`: 逐次、`limits/gap = 0`、`randomization/randomseedshift = 種` | 1T だけ |

- HiGHS・SCIP の設定は analysis/vshighs_20261117・analysis/vsscip_20261117 (gap240 が使った結果) と同じ worker・同じ値。
  - HiGHS の threads は 1T なら 1、4T なら 4。1.15.1 は parallel=choose のままでは木の探索が 1 本 (`run_miplib_benchmark.py` の注記)。
    vshighs と同じにするため、`ENOMOTO_BENCH_HIGHS_PARALLEL` は付けない。
  - SCIP は既定で逐次なので 1T だけ。vsscip と同じく、当方の 1T と比べる。
- 1 問あたり 9 回 (1T 5 腕 + 4T 4 腕)、計 2160 回。nolcg を外すなら `plan.py K --no-nolcg` で 1680 回。

### 1.1 nolcg の印

`cfg.NOLCG` = `LCGTHREAD=0`・`LCGBANK=0`・`LCGBANK_FIX=0`・`LCGCONT=0`・`LINLEARN=0`。

コードを読んで決めた (ビルドなし)。読み方の決まりは src/lib.rs。`env_def!` は `0`・`off` で切、`env_str!` は呼ぶ側の書き方で決まる。

- **既定で動く LCG の入口は 2 つ**。探索役 (Engine) を作る道のうち、既定で入っているのはこの 2 つだけ:
  - `LCGTHREAD` (既定 `efizo`): 2 スレッド以上の外側の求解で、LCG の専用スレッドを立てる (lcgthread.rs:83-93)。
  - `LCGBANK` (既定 `pieqo`): 1 スレッドの木の取り分の LCG (hybrid.rs:187-197)。専用スレッドが立たないとき (メモリ不足など) は 4T でもこちらに戻る (solver.rs:25500-25504)。
  - 前例: analysis/lcgproof_20261207/plan.py の `nolcg` もこの 2 つだけを `0` にしている。
- **既定で入っている子の印** (親を切れば働かない。念のため明示して切る):
  - `LCGBANK_FIX` (既定 `ac`、LCGBANK の中だけ)。
  - `LCGCONT` (既定 5) と `LINLEARN` (既定 `1cdrg`): Engine の中だけ。`LINLEARN` は空文字では入ったままなので `0` を置く。
- **切らないもの**:
  - `LCGTBL`: 木の衝突の溜めの印付きの伝播でも読まれる (conflict_pool.rs:1227・1451、既定の `LIT_EXPLAIN=sig`)。`0` にすると LCG と関係ない木の動きまで変わる。
  - `DET1T` の `k`・`DLSTRICT` の `l`・`PARKWAIT`: LCG の部分は親を切れば働かない。印にはほかの部品も含まれる。
  - `KNOW`・`KNOWGUARD`・`CLOSESTOP`・`LIT_EXPLAIN`: LCG 専用ではなく、木全体の仕組み。
- **既定で切の印** (`PRELCG`・`LCG2`・`LCGF`・`HYBRID`・`CORE`・`CUBE` など): 置かない。`0` を置くと入るものがある (`LCG2`・`LCGF`・診断の印の多く)。
  run.py は `ENOMOTO_` の環境変数を全部外してから腕の印を足すので、未設定になる。
- **未確認**:
  - `LCGBANK=0` では、hy_metrics_on による退化度などの数え (solver.rs:16779・21326・24756) も止まる。数えるだけで道筋は変えないと見ている。

## 2. 手順

1. **BUILD を決める**: 統合が一区切りついた先端のコミットを `cfg.py` の `BUILD` に書き (40 桁)、`plan.py K` で `shards.json` を作ってコミット・push する。
   BUILD で cargo test・`analysis/protoscreen_20261124/check_default.py` が通っていること。
2. 各台 (分担 K) で (rel240c の README 2 節と同じ。版・印だけ違う):
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_rel240d FETCH_HEAD     # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_rel240d
git checkout <BUILD> -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat <BUILD> -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache
# 3. ビルドと確かめ
pip install -e .
python -c "import highspy, importlib.metadata as m; print(m.version('highspy'))"          # 1.15.1
python -c "import pyscipopt as s; m = s.Model(); print(s.__version__, m.getMajorVersion(), m.getMinorVersion(), m.getTechVersion())"   # 6.3.0 10 0 2
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」
# 4. PyPI 0.2.1 を別の venv に入れる (PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
python3 -m venv .v021env && .v021env/bin/pip install --no-index /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
#   (scripts/setup_pypi.sh 0.2.1 <wheel> でもよい。こちらは venv に highspy も PyPI から入れるが、v021 の腕は highspy を使わない)
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/rel240d_20261209/run.py K         # → analysis/rel240d_20261209/res_sK.jsonl (作業木の中)
```
- run.py は始めに、入っている enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が BUILD と同じか (道は `:/src` の形)、
  0.2.1 の venv・highspy 1.15.1・pyscipopt 6.3.0 / SCIP 10.0.2 かを確かめ、違えば止まる。
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み・台の再起動・取り直し (`--retake=印`)・手伝い (`takeover.json`、`--tail`) は rel240c と同じ。
  手伝いは、渡された回を問題の組ごとに終わりから逆順に回す。

## 3. 見積りと台の数

(試しの後で書く)
