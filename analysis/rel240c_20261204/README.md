# rel240c: 今の既定を 240 問で PyPI 0.2.1 と比べ直す (2026-12-04)

親 (HEAD5) の依頼 (利用者の依頼)。rel240b (analysis/rel240b_20261203) と同じ形で、240 問・種 1・{1T, 4T}・600 秒。取りまとめ: J4XT。

## 1. 版と設定

- **BUILD = 3ebfad861** (全分担で同じ。run.py が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる)。
  次の 3 つの既定化が入った先端 (git log と docs/improvement_history.md で確かめた):
  - LCGBANK=pi (Gm3w、3ebfad861)
  - LSBOOST=od (EwwjY、fe051d7f7)
  - FEAS_EARLY_SPLIT を既定から外す (H7if、08fbdf3a0。BG_DETERM_WAITCUT・PROBE_SEQ・CUTSEL_PROBE_WORK の既定化も同じ節)
  rel240b の BUILD (d19f4afa3) の後に入った既定化 (candp2 の all など、docs/improvement_history.md の 2026-12-03〜04 の節) も含む。
- BUILD で cargo test 460 通過、check_default 6 問一致 (J4XT の台。qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)。

| 名前 | 中身 |
|---|---|
| `v021_t1`・`v021_t4` | PyPI の enomoto-solver 0.2.1 の既定 (`<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない) |
| `def_t1`・`def_t4` | BUILD の既定 |

## 2. 分担と手順

`plan.py 12` → `shards.json` (960 回、見積り各 8.9 時間、分担 8 は遅い台 GGo5 用に 7.1 時間): 同じ問題の 4 回は同じ分担で続けて回す。
見積りは rel240b の実時間なので、ほぼそのとおりかかる見込み。

| 分担 | 台 |
|---|---|
| 0 | J4XT |
| 1 | FVbj |
| 2 | Fd1i |
| 3 | FnawU |
| 4 | FKBv |
| 5 | GZRx |
| 6 | GcYE |
| 7 | FMjE |
| 8 | GGo5 |
| 9 | Hwbw |
| 10 | HNG2 |
| 11 | Gzru |

各台 (分担 K) の手順 (rel240b の README 3 節と同じ。版と check_default の値だけ違う):
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木 (worktree) を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_rel240c FETCH_HEAD     # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_rel240c
git checkout 3ebfad861 -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat 3ebfad861 -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache     # 問題のファイルを使い回す (なければ自動で取る。fetch は最後の ENDATA を確かめる)
# 3. ビルドと確かめ
pip install -e .                                               # (か maturin develop --release)
python -c "import highspy" || pip install highspy==1.15.1
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」(qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)
# 4. PyPI 0.2.1 を別の venv に入れる (PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
sh scripts/setup_pypi.sh 0.2.1 /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # → .v021env、最後に「v021 0.2.1 …」
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/rel240c_20261204/run.py K         # → analysis/rel240c_20261204/res_sK.jsonl (作業木の中)
python analysis/rel240c_20261204/prog.py                       # 進み
```
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み (区切りごと): 本体のチェックアウトに写して `git add -f` で commit し、fetch + merge の後 push する (rebase・force-push はしない)。
- 台の再起動で機械が変わることがある (行の cpu 欄)。同じ問題の回が 2 台に分かれたら、その問題だけ `--retake=印` で取り直す (rel240b の分担 10)。

## 3. 集計

`python analysis/rel240c_20261204/summ.py`: rel240b の summ.py と同じ形 (比 (ずらし 10 秒、600 秒)、解けた数、v021 だけ・def だけ、
1.25 倍超の遅れ、時間切れの問題の主ギャップと PI、600 秒の越え、誤答、成分分解の疑いの回を PI から外す)。
対は def/v021 と、def/prevdef (prevdef = rel240b の def、前の既定 d19f4afa3。台は違うので揺れを含む)。

(結果は終わってから)
