# fuzz の台本にスレッド数を渡す (親 HEAD5 の依頼、12-07)

EwwjY の報告 (analysis/prelcg_20261206/README.md、`thr/sitecustomize.py`) と、bigbound の調べ (analysis/bigbound_20261207 の 1 節) で分かった件。

## 1. 何が起きていたか

- `Model.solve` は `threads` を渡さないと、`enomoto_solver.default_threads()` (使える CPU の数 + 1 の半分。この機械は 4 CPU なので 2) を使う。
  環境変数 `ENOMOTO_MIP_THREADS` は見ない (src/mip/mod.rs の `solve_mip`: 木のスレッド数は引数 → `ENOMOTO_MIP_TREE_THREADS` → Python の既定)。
- fuzz の台本はどれも `threads` を渡していなかった。そのため、これまでの「1T・4T の fuzz」は、どちらも木を 2 スレッドで解いていた。
- しかも `ENOMOTO_MIP_THREADS` は、根のサブ MIP・Feasibility Jump を別スレッドで回すかなどの判定 (`solver::mip_threads`) にだけ効く。
  「1T」は、木が 2 スレッドなのにこの判定だけ 1 という、普段の使い方にない組み合わせだった。
  - fuzz_objint・fuzz_slack は台本の中で `ENOMOTO_MIP_THREADS` を 1 にしていたが、同じく木は 2 スレッドだった。
- 例外: `scripts/mip_fuzz_components.py` (`FUZZ_THREADS`)、`analysis/prelcg_20261206/fuzz_rcbig.py` (EwwjY が直した)、
  `scripts/mip_fuzz_bigbound.py` (bigbound で作った) は渡していた。

## 2. 直し

台本の `Model.solve` に、次を足した (`ENOMOTO_MIP_THREADS` があればその数、なければライブラリの既定で、今までと同じ)。

```python
threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None
```

直した台本 (27 本):

- scripts/mip_fuzz_vs_highs.py。次は、この台本の `ours` を読み込んで使うので、合わせて直る。
  - benchmarks/equiv2_bug_20261022/fuzz_tiny.py
  - analysis の fuzz_cutconf・fuzz_eqrst・fuzz_bigact・linlearn の fuzz_check、benchmarks/tinywidth の fuzz_mixtiny など
- scripts/mip_fuzz_clique.py・fixed_charge・genlazy・mcf・symmetric。
  - mip_fuzz_components は `FUZZ_THREADS` がなければ `ENOMOTO_MIP_THREADS` を見るようにした。
  - mip_fuzz_bigbound はなければ 1 だったのを、なければ既定にそろえた。
- release019・comboharm の fuzz.sh が呼ぶもの: analysis/objint_20261112/fuzz_objint.py、analysis/wrongans_20261112/seed14/fuzz_slack.py
  (fuzz_tiny・mip_fuzz_vs_highs は上)。
- analysis の残りの fuzz:
  - drcr・fuzz_tiny_classify の fuzz_repair・hybrid の fuzz_objprobe (子のプロセスの中の呼び出し)・implint_tu・lcgleafq の fuzz_fc_big・lscut
  - parint の fuzz_dupcols・robust2・scipsym・slackcol の fuzz_slack・slowm・sym_of・symdyn・vb01・vsscip_slow の fuzz_g1
  - benchmarks/term_check の fuzz_limits

確かめ (`thrcheck.py`: `Model.solve` に渡った `threads` を数える):

- `ENOMOTO_MIP_THREADS=1`・`4` で 1・4 が渡る。
- 環境変数なしでは `None` (既定) が渡る。fuzz_objint・fuzz_slack は台本の中で 1 にしているので 1。

## 3. 各セッションの回し方

リポジトリの根から、1 本ずつ (同時に回さない):

```bash
bash analysis/fuzzthreads_20261207/fuzz_default.sh 1   # 本当の 1T
bash analysis/fuzzthreads_20261207/fuzz_default.sh 4   # 本当の 4T
```

- `ENOMOTO_*` の環境変数を全部外して回す (既定の道筋)。
- 試作の確かめは、台本を写して `export ENOMOTO_MIP_…=…` を足す。または台本を 1 本ずつ、例えば
  `ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_XXX=1 python3 scripts/mip_fuzz_vs_highs.py 300 0` の形で回す。
- 各本の頭に `THREADS-SEEN {スレッド数: 2}` が出る。ここが指定と違えば、その台本がまだスレッド数を渡していない。
- 中身は 15 本。
  - release019 の 7 本
  - mip_fuzz_bigbound 1000 種 (2000 問)、fuzz_rcbig 1000 big
  - clique 500・fixed_charge 500・genlazy 500・symmetric 200・components 200・mcf 200
- ログは `analysis/fuzzthreads_20261207/fuzz_logs/t<スレッド数>/` (コミットしない)。
- `analysis/prelcg_20261206/thr/sitecustomize.py` (PYTHONPATH で `threads` を足す回避) は、もう要らない。付けたままでも同じ値が渡るだけ。
- 自分で fuzz の台本を作るときは、`Model.solve` に上の `threads=...` を渡す。

## 4. 結果 (既定、`fuzz_default.out`)

本当の 1T・4T の両方で、15 本すべて誤答 0・不一致 0。

| 本 | 1T | 4T |
|---|---|---|
| fuzz_tiny 400 × 2 | 0 | 0 |
| fuzz_highs 300 | 0 | 0 |
| fuzz_objint 1000 × 2 | 0 | 0 |
| fuzz_slack 1000 × 2 | 0 | 0 |
| fuzz_bigbound 2000 問 | 0 | 0 |
| fuzz_rcbig 1000 big | 0 | 0 |
| clique 500・fixed_charge 500・genlazy 500 | 0 | 0 |
| symmetric 200・components 200・mcf 200 | 0 | 0 |

- 道筋が変わったことは数えにも出ている。fuzz_objint の「nodes>0」(木を開いた問題の数) は、次のとおりだった。
  - 前の「1T・4T」(どちらも木は 2 スレッド): 約 55 (bigbound の回)。
  - 本当の 1T: 356・330。
  - 本当の 4T: 29・26。
- cargo test 474 通過 (取り込んだ src の変更の後)。
- check_default: 6 問とも基準と一致 (`check_default.out`)。

## 5. ほかの、threads を渡していない台本 (確かめだけ、直していない)

計測の台本の多く (`run.py` の形) は、`scripts/run_miplib_benchmark.py --worker-ours … --threads N` を通す。
この台本は `m.solve(None, False, time_limit, None, None, threads)` と位置で渡しているので、問題ない。
ほかの計測 (`eno_run.py`・`run1.py`・`lpbench.py`・`logrun.py` など) も、`threads` を位置か名前で渡している。

渡していないもの (`.solve(` を探し、6 番目の位置の引数か `threads=` がないもの):

| 台本 | 種類 |
|---|---|
| scripts/ab_bench.py・ab_bench_large.py・run_mittelmann_benchmark.py・singular_stress.py・lp_fuzz_vs_highs.py | LP の計測・fuzz。整数変数がなければ `solve_lp` を 1 回呼ぶだけで、木のスレッド数は効かない (LP の同時実行の数は既定のまま) |
| analysis/presolve_pipeline_20260924_data/sweep.py・singular_fix_a_20261102/lp_check.py | LP (`root_solver=None`) |
| analysis/wrong3470_20261114/min7545.py・ours.py・shrink.py・shrink_obj.py | 誤答 1 問の縮小・再現 (既定の 2 スレッドで解く) |
| analysis/wrongans_20261112/seed14/rep14.py・shrink.py・shrink2.py | 同上 |
| analysis/cand1113_20261112/slack240.py・fuzz_tiny_classify_20261103/repair_seeds.py | 同上 |
| examples/smoke_test.py | 使い方の例 (既定で解くのが正しい) |

- `s.solve(m)` (OR-Tools の CP-SAT)・`lu.solve`・`np.linalg.solve` などは対象外。
- tests/ の `Model.solve` も、既定の確かめなので直していない。
