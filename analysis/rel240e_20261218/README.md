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
# 別の作業木を 740b3dce7 (src は BUILD と同じ、台本と分担の表を含む) で作り、そこでビルドして回す (Ei45 などはこの形で回した)
#   git worktree add --detach ../es_rel240e 740b3dce7 && cd ../es_rel240e && bash scripts/build_checked.sh
# (src などだけ git checkout で BUILD に戻す形は、作業木に未コミットの変更が残るのでプレフライトが止める。使わない)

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

## 3. 集計 (HJZ2、12-19、`summ.py` → `summ.txt`)

`summ.py` は rel240d の summ.py の写しで、腕を def・v021 の 1T・4T に絞った。比はずらし幾何平均 (ずらし 10 秒、解けない回は 600 秒) の def / v021、
1 より小さければ今の既定が速い。95% 区間は問題の間のばらつき (種 1 つ)。

- 960 回そろった (分担 7 は GcYE の res_s7.jsonl と、HEAD5 の手分けの res_s7_<台>.jsonl 7 つ)。足りない回 0。
- 誤答 (既知の値・対の最適値の食い違い、最適と実行不能の衝突) は 0 件。
- crash・killed は 5 回で、どれも v021: neos-3402454-bohle (1T killed RSS 9.7 GB・4T crash RSS 13.3 GB)、neos-5114902-kasavu (1T・4T killed)、
  rail02 (4T crash RSS 13.6 GB、16 GB の台でメモリ切れとみる)。def の memory_limit は neos-4413714-turia の 4T (ソルバー自身が RSS 12 GB で止めた) の 1 回。
  解けない回として 600 秒で数える。
- 台のまじり: 対の 2 回の cpu 欄が違う組はその対から外す。外れたのは 4T の savsched1・trento1 (Gw2y・Hmfg2 で再起動をまたいだ。
  1T の対は同じ台でそろっているので残る)。co-100・square41 は 1T と 4T で台が違うだけで、各対の中ではそろっている。

| スレッド | 集合 | 組 | def / v021 | 95% 区間 | 解けた数 (v021 → def) | 解なし (v021 → def) |
|---|---|---:|---:|---|---|---|
| 1T | M 186 問 | 186 | 0.843 | [0.754, 0.942] | 79 → 90 | 14 → 10 |
| 1T | 240 問 | 240 | 0.850 | [0.777, 0.930] | 87 → 102 | 32 → 20 |
| 4T | M 186 問 | 185 | 0.866 | [0.784, 0.958] | 103 → 109 | 9 → 5 |
| 4T | 240 問 | 238 | 0.872 | [0.804, 0.945] | 114 → 124 | 24 → 13 |

時間切れの問題 (対の両方が解けなかった、既知の値のある問題) の主・双対ギャップ (|z − z*| / max(|z|, |z*|) の平均、勝ち / 負けは def から見て):

| スレッド | 集合 | 問題 | 主ギャップ v021 → def | 主の勝ち / 負け | 双対ギャップ v021 → def | 双対の勝ち / 負け |
|---|---|---:|---|---|---|---|
| 1T | 240 問 | 133 | 0.3168 → 0.2492 | 63 / 29 | 0.2430 → 0.2023 | 62 / 36 |
| 4T | 240 問 | 108 | 0.2577 → 0.1871 | 53 / 28 | 0.2328 → 0.1934 | 45 / 34 |

- rel240d (12-09〜12-12、版は当時の既定) の def/v021 は 1T 0.909 [0.837, 0.987]・4T 0.904 [0.830, 0.985]、解けた数 1T 88 → 95・4T 112 → 117。
  今回は 1T 0.850・4T 0.872 で、解けた数は 1T 87 → 102・4T 114 → 124。v021 の側は同じ版なので、v021 の解けた数の差 (1T 88 → 87・4T 112 → 114) は台と時間の境目の揺れ。
- v021 だけ解けた: 1T neos-1456979 (def は時間切れ)、4T neos-4413714-turia (def は memory_limit)・tbfp-network (def は時間切れ、v021 190.6 秒)。
- 1.25 倍超の遅れは 1T 15 問・4T 24 問。大きいのは 1T の pg 6.69 (def 156.9 秒 / v021 15.0 秒)・neos-911970 5.38・neos-1171448 5.16・nursesched-sprint02 2.66、
  4T の neos-1456979 3.98・tbfp-network 3.04・cbs-cta 2.60・n2seq36q 2.60。一覧は summ.txt。
- 上限 600 秒を 2 秒より多く越えた回は 16 回で、def は s100 4T の +53.2 秒 (wall 655.3 秒) の 1 回だけ。残り 15 回は v021
  (最大 neos-5049753-cuanza 1T +56.0 秒・buildingenergy 4T +43.1 秒)。
- 気になる記録: mzzv42z def_t4 は最適 −20540 を返したが、暫定解の記録 (result.trace、MIP-INC の行) に −24740〜−39310 (最適値より良い値) が 9.88 秒から並ぶ。
  答えは正しく、記録の値だけが最適値を越えている。1T の記録は −19230〜−20540 で正しい。4T の記録の値の出し方 (再スタートの後か、別のスレッドの問題の目的の定数項) を別に調べる。
