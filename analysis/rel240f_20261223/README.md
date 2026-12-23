# rel240f: 240 問を今日の既定がそろった先端の既定 1 腕で回す (2026-12-23、HEAD5 の依頼、Gkoa)

前の rel240 (rel240d・rel240e) の結果と並べて、今の既定の位置を見る。

- 腕: `def_t1`・`def_t4` (版 `cfg.BUILD` の既定、環境変数なし) の 1 腕だけ。HiGHS・SCIP・前の版・PyPI 0.2.1 は入れない。
- 種 1、600 秒、240 問 (`problems.json`、rel240d・rel240e と同じ)。480 回。
- 4 分担 (`shards.json`): `plan.py 4 --arms1=def --arms4=def` で作り、各分担の中で 1T の回を全部先に、続けて 4T に並べ替えた。
  - 見積りは rel240e の def の実時間で、各分担 12.1 時間 (FcsJ が空いたので 3 分担から 4 分担に分け直した、HEAD5 の依頼)。
- 台と分担: Gkoa=0・HNG2=1・HsTC=2・FcsJ=3。
- 台本は rel240e の写し (`run.py`・`plan.py`・`summ.py`)。`cfg.py` だけ腕を def にした。計測中の印・プレフライト・台の識別は rel240e_prep の README のとおり。
- 版 `cfg.BUILD` は、GZRx が RHDIVE の rhd0 を既定にして push した後の先端 (docs/improvement_history.md の 12-23 の節に rhd0 が載った後)。決まったら書く。

## 1. 各台の手順 (リポジトリの根から)

```
# 1. 取り込みとビルド (計測中の印があれば build_checked は止まる)
git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
bash scripts/build_checked.sh
git rev-parse HEAD        # cfg.BUILD 以降であること (run.py が src・python・Cargo.*・pyproject.toml が BUILD と同じかを確かめる)
# 取り込んだ先端で src などが BUILD より新しくなって run.py が「cfg.BUILD と違う」で止まるときは、
# 別の作業木を BUILD で作り、そこでビルドして回す:
#   git worktree add --detach ../es_rel240f <BUILD> && cd ../es_rel240f && bash scripts/build_checked.sh

# 2. 計測の前の確かめ (OK であること。drop_caches はしない)
PYTHONPATH=<highspy 1.16.1 の置き場> bash scripts/preflight.sh

# 3. 計測 (K は分担の番号。6900 秒の上限で止まったら同じコマンドで続きから)
PYTHONPATH=<highspy 1.16.1 の置き場> timeout 6900 python3 analysis/rel240f_20261223/run.py K
#   → analysis/rel240f_20261223/res_sK.jsonl
```

- 計測の間は、ビルド・push・作業木の src・python を変える取り込みをしない (run.py の印で push_checked・build_checked が止まる)。
- 約 6900 秒ごと (run.py が止まったとき) に、`git add -f analysis/rel240f_20261223/res_sK.jsonl` でコミットし、push_checked で push してから続ける。
- 全部終わったら同じように push し、Gkoa に知らせる (集計は `summ.py`)。
