# primal4t: 4T で解探しの弱い問題を今の既定で測り直し、0.2.1 からの退行の原因を調べる (2026-12-10)

親 (HEAD5) の依頼 (利用者の承認済み)。取りまとめ: FnawU。

背景: rel240c (analysis/rel240c_20261204、版 3ebfad861、600 秒、種 1) の 4T で、解なし、または最適値から 10% 以上離れた問題があり、
一部は PyPI 0.2.1 の 4T より悪い。利用者は多スレッドで動かす前提。

## 1. 版と設定

- **BUILD = 7e562b37e** (全分担で同じ。run.py が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる)。
  依頼では FcsJ の根の一括の既定化 (PRELCG・ROOTLCG・RR2・ROOTLPP=twx) が push 済みならその先端を使うことになっていたが、
  2026-12-10 23:40 UTC の時点では push されていない (src で PRELCG・ROOTLCG・ROOTLPP はどれも `env_str!` の既定オフ) ので、
  その時点の先端 7e562b37e で始めた。rel240c の版 (3ebfad861) の後に入った既定化 (LCGTHREAD の w など、docs/improvement_history.md) を含む。

| 名前 | 中身 |
|---|---|
| `v021_t4` | PyPI の enomoto-solver 0.2.1 の既定、4 スレッド (`<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない) |
| `def_t4` | BUILD の既定、4 スレッド |

- 600 秒、種 1〜3 (`ENOMOTO_T_MIP_SEED`)。
- 記録: 行の result (status・objective・time など)、def の暫定解の履歴 result.trace ([[秒, 値], ...]、`ENOMOTO_MIP_TRACE_INC`。
  最初の解の時刻・目的値は trace の最初、最終の目的値は objective)。0.2.1 にはこの診断がないので、v021 は最終の値だけ。
- 解を出した部品: 本計測では取らない。`ENOMOTO_MIP_LOG` の `MIP: new incumbent … [部品]` で分かるが、ログの有無で分かれる箇所
  (fold.rs など) があり道筋が変わりうるので、rel240c とそろえた本計測には付けない。段 2 で候補の問題だけログ付きで別に回す。

## 2. 問題 (46 問、problems.json)

- 解なし 19 (`nosol`): rel240c の def_t4 で解なし。
- 10% 以上 23 (`far10`): 最適値 (solu.json) から 10% 以上離れた。
- 0.2.1 より少し悪い 4 (`worse021`)。

## 3. 分担と手順

`plan.py 5` → `shards.json` (276 回、見積り各 9〜9.8 時間): 問題ごとに分け、同じ問題の 6 回 (種 3 × 腕 2) は同じ分担で続けて回す
(同じ (問題, 種) の 2 腕は続けて、腕の順は交互)。

| 分担 | 台 |
|---|---|
| 0 | FnawU |
| 1 | GZRx |
| 2 | GcYE |
| 3 | FMjE |
| 4 | FKBv |

各台 (分担 K) の手順 (rel240c の README 2 節と同じ形。版だけ違う):
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木 (worktree) を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_primal4t FETCH_HEAD    # (rel240c の作業木 /home/user/es_rel240c を使い回してもよい: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_primal4t
git checkout 7e562b37e -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat 7e562b37e -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache     # (なければ自動で取る)
# 3. ビルドと確かめ
pip install -e .
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」
# 4. PyPI 0.2.1 の venv (.v021env)。rel240c の作業木を使い回すなら既にある。なければ rel240c の README 2 節の 4 (wheel は枝 wheels-v021、
#    sha256 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f、PyPI からは入れない)
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/primal4t_20261211/run.py K        # → analysis/primal4t_20261211/res_sK.jsonl (作業木の中)
python analysis/primal4t_20261211/prog.py                      # 進み
```
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み: 本体のチェックアウトに写して `git add -f` で commit し、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` で push する
  (cargo test が走ることがあるので、計測の回の合間 (2 時間の上限で止まった後、回し直す前) に行う)。
- 台の再起動で機械が変わることがある (行の cpu 欄)。同じ (問題, 種) の 2 腕が 2 台に分かれたら、その組を `--retake=印` で取り直す。

## 4. 結果

(計測中)

## 5. 段 2: 退行の原因

(段 1 の後)
