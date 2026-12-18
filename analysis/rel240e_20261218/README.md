# rel240e: 240 問を今の既定と PyPI 0.2.1 で比べる (利用者の依頼・HEAD5 2026-12-18、HJZ2)

- 腕: `def_t1`・`def_t4` (今の既定、版は `cfg.BUILD`) と `v021_t1`・`v021_t4` (PyPI の enomoto-solver 0.2.1 の既定)。HiGHS・SCIP は入れない。
- 種 1、600 秒、240 問 (`problems.json`、rel240d と同じ)。8 分担 (`shards.json`、`plan.py 8 --arms1=def,v021 --arms4=def,v021`)、960 回。
  - 見積りは各分担 12.7 時間 (rel240d の def・v021 の実時間から)。
  - 同じ問題の 4 腕は同じ分担 = 同じ台で続けて回す。
- 台本は analysis/rel240e_prep_20261214 の写し (`run.py`・`plan.py`)。`cfg.py` だけ腕を def と v021 にした。
  プレフライト・計測中の印・台の識別の記録は rel240e_prep の README 2・3・5 節のとおり。
- 台と分担: Gw2y=0・FMjE=1・Hmfg2=2・JCST=3・FVQq=4・GU3W=5・Ei45=6・GcYE=7。
- 版 `cfg.BUILD` = `1f2b738e2` (2026-12-18 12:44 UTC の先端)。GtSC の ALLBACK は試作 (既定は切) のままなので待たずにこの先端にした。
  この台で check_default 全部一致、cargo test は push_checked で通した。

## 1. 各台の手順 (リポジトリの根から)

```
# 1. 取り込みとビルド (計測中の印があれば build_checked は止まる)
git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
bash scripts/build_checked.sh
git rev-parse HEAD        # cfg.BUILD 以降であること (run.py が src・python・Cargo.*・pyproject.toml が BUILD と同じかを確かめる)
# 取り込んだ先端で src などが BUILD より新しくなっていて run.py が「cfg.BUILD と違う」で止まるときは、
# 次で src などだけ BUILD に戻してから build_checked をやり直す (計測の後に git checkout HEAD -- 同じ道 で戻す)
#   git checkout 1f2b738e267f119c52cc230e8ff2ae7abac92b3b -- src python Cargo.toml Cargo.lock pyproject.toml

# 2. PyPI 0.2.1 の venv (wheel は枝 wheels-v021 のもの。PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
[ -x .v021env/bin/python ] || python3 -m venv --system-site-packages .v021env
.v021env/bin/pip install -q --no-index /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
.v021env/bin/pip install -q highspy==1.16.1
.v021env/bin/python -c "import importlib.metadata as m, enomoto_solver as e, highspy; print(m.version('enomoto-solver'), e.__file__, highspy.Highs().version())"
#   → 0.2.1 <repo>/.v021env/.../enomoto_solver/__init__.py 1.16.1

# 3. 計測の前の確かめ (OK であること。drop_caches はしない)
PYTHONPATH=<highspy 1.16.1 の置き場> bash scripts/preflight.sh

# 4. 計測 (K は分担の番号。2 時間の上限で止まったら同じコマンドで続きから)
PYTHONPATH=<highspy 1.16.1 の置き場> timeout 6900 python3 analysis/rel240e_20261218/run.py K
#   → analysis/rel240e_20261218/res_sK.jsonl。全部終わったら logs は残らない (結果の行に暫定解の履歴・WARNING を持つ)
```

- **v021 の venv に highspy 1.16.1 を入れる理由**: run.py は v021 の腕を回すとき PYTHONPATH を外す (今の版を読ませないため)。
  0.2.1 の worker は `import highspy` をするので、highspy を PYTHONPATH でしか読めない台では v021 の腕が全部 crash する
  (この台の試しで 8 回中 4 回 crash、venv に入れて直った)。system の site-packages に highspy 1.16.1 がある台でも、入れておいてよい。
- PYTHONPATH の highspy: system に highspy 1.16.1 がある台は PYTHONPATH なしでよい (preflight が import した版を確かめる)。
- 計測の間は、ビルド・push・作業木の src・python を変える取り込みをしない (run.py の印で push_checked・build_checked が止まる)。
- 終わったら `git add -f analysis/rel240e_20261218/res_sK.jsonl` でコミットし、push_checked で push する。

## 2. 試し (この台、`shards_try.json`・`res_try.jsonl`)

neos8・markshare_4_0 × 4 腕 × 10 秒。v021 の venv に highspy を入れる前は v021 の 4 回が crash、入れた後は 8 回とも最適
(neos8: def 1T 5.7 秒・v021 1T 4.6 秒、markshare_4_0: def 0.006 秒・v021 1T 5.8 秒)。

## 3. 集計

全部そろった後に HJZ2 が rel240d と同じ表で集計する (ずらし幾何平均の比と区間、解けた数、解なし、時間切れの主・双対ギャップの勝ち負け)。
