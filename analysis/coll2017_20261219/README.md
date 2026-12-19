# coll2017: MIPLIB 2017 collection の benchmark 以外の 372 問で、今の既定・PyPI 0.2.1・HiGHS 1.16.1 を比べる (利用者の依頼・HEAD5 2026-12-19、FKBv)

- 腕は 3 つ × 1T・4T:
  - `def`: 今の既定。版は `cfg.BUILD`。
  - `v021`: PyPI の enomoto-solver 0.2.1 の既定。rel240e と同じ `.v021env`、枝 wheels-v021 の wheel、sha256 `50372d93…51d3f`。
    2026-12-19 に HEAD5 が追加した (利用者の決定)。
  - `highs`: highspy 1.16.1。rel240d の highs 腕と同じ設定 (threads、mip_rel_gap = 0)。
- 狙い (HEAD5): 汎化の確かめ。
  - 開発で既定の採否を決めたのは benchmark 240 問 (rel240e で def/v021 は 1T 0.850・4T 0.872)。
  - collection でも同じほど v021 から良くなっているか、HiGHS との差が同じかを見る (6 節)。
- 種 1、600 秒、372 問 (`problems.json` の `all`)。
  - 12 分担 (`shards.json`、`plan.py 12`、HEAD5 の指定)、2232 回。
  - 見積りは各分担 19.6〜20.0 時間 (2 節)。
  - 同じ問題の 6 腕は同じ分担 = 同じ台で続けて回す。
- 台本は analysis/rel240e_20261218 の写し:
  - `run.py`: 計測中の印の文だけを変えた。
  - `plan.py`: 見積りを MIPLIB の状態ごとの平均にした。
  - `cfg.py`: 腕を def・v021・highs にした。
  - 新しく足したもの:
    - 選定の `select.py`。
    - 正解の値との照合の `check.py`。
    - 集計の `summ.py`: rel240d の summ.py をもとに、240 問の値と並べる形にした。
- プレフライト・計測中の印・台の識別の記録・2 時間の上限ごとの回し直しは rel240e と同じ。
- 版 `cfg.BUILD` = `1219e19da7fd93421432ca16f8fd078df542379e` (2026-12-19 の先端)。
  - binpack の既定化 (0930a4e93) と、暫定解の記録の直し (7b48bac50) の後。
  - 7b48bac50 は記録 (result.trace) だけの直しで、集計の「記録の最良より悪い答え」に効く。
  - この台で check_default 全部一致。cargo test は push_checked で通した。

## 1. 選び方 (`select.py`、根拠)

入力は MIPLIB のサイト (https://miplib.zib.de/) の次の 4 つ。写しは `raw/` に置く。`tag_collection.html` は 1.3 MB なのでコミットしない (`select.py --fetch` で取り直す)。
- `downloads/collection-v1.test`: 1065 問。
- `downloads/benchmark-v2.test`: 240 問。
- `downloads/miplib2017-v38.solu`: 2026-12-19 の最新の正解の値。
- `tag_collection.html`: 問題ごとの状態・列・行・非零の数・タグ。→ `meta.json`。

1. **collection から benchmark を除く**: 825 問。
2. **正しさを確かめられるもの**: 次のどちらか。
   - solu が `=opt=` で、状態が easy: 341 問。
   - solu が `=inf=`: 31 問 (状態は問わない。easy 25・hard 6)。

   外したもの:
   - `=opt=` で状態が hard の 62 問 (`problems.json` の `extra_hard_opt`)。
     - 理由: hard は「どのソルバーも 1 時間では解けていない」問題なので、600 秒ではほぼ両腕とも時間切れになる。
     - 確かめられるのは主ギャップだけで、見積り (2 節) では 1 問 40 分を食う。
     - 足すなら `plan.py --problems=extra_hard_opt` で別の分担表にできる。
   - `=best=` (open、最適値が未知): 205 問。
   - `=unbd=`・`=unkn=`: 21 問。
3. **タグ numerics を外す**: 数値の怪しい印。
4. **非零の数 ≤ 2,000,000**。
   - 台はメモリ 16 GB・4 コア。
   - rel240d (benchmark 240 問) で、非零 ≤ 2M の問題の各腕の最大の常駐メモリは 13.5 GB (savsched1 の def_t4、非零 1.77M)。
     - 16 GB に収まっていて、まだ余裕がある。
   - 2M を超える問題では、メモリが読めない。
     - 非零で並ばない: 4.2M の neos-5114902-kasavu が 11 GB、27M の square47 が 12.6 GB。
     - 大きい問題ほど 600 秒の大半を読み込み・前処理で使う。
   - 上限を 4M に上げても 18 問増えるだけ (434 → 452) なので、安全な側にした。

結果: **372 問** (opt 341・inf 31)。`solu.json` は選んだ問題と extra の正解の値。

## 2. 見積りと台の数

- 選んだ問題は rel240d にないので、問題ごとの実時間は分からない。
- そこで、rel240d (種 1・600 秒) の実時間を MIPLIB の状態ごと・腕ごとに平均して見積もった (`shards.json` の `est_per_arm_s`)。
- def の値は rel240d の def (12-11 の既定) のもの。

| 状態 | def_t1 | def_t4 | v021_t1 | v021_t4 | highs_t1 | highs_t4 | 1 問 6 腕 | 出どころの問題の数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 393 秒 | 337 | 418 | 359 | 397 | 378 | 2282 秒 | 234 |
| hard | 604 | 603 | 662 | 494 | 608 | 610 | 3581 | 5 |

- 合計 237.9 時間 (速さ 1 の台。2 時間ごとの回し直しの手間は入れていない)。
- 台の数ごとの 1 台あたり (`plan.py K`):

| 台の数 | 6 腕 (2232 回) | 1T だけ (3 腕、1116 回、`--arms4=`) |
|---:|---:|---:|
| 8 | 29.5〜30.1 時間 | 15.6〜15.9 時間 |
| 10 | 23.4〜24.1 時間 | |
| 12 | 19.6〜20.0 時間 | |
| 16 | 14.6〜15.2 時間 | |

- HEAD5 の指定で 12 分担にした (各 19.6〜20.0 時間)。372 問のまま。
- benchmark は「解くのに手応えのある」問題として選ばれた集まり。collection の easy にはもっと易しい問題が多いはずなので、実際は見積りより短くなる見込み。
- 見積りより遅れた分担は、rel240c と同じ手伝い (`takeover.json` と `--tail`) で、終わりの組を空いた台に渡す。

## 3. 各台の手順 (リポジトリの根から)

```
# 1. 取り込みとビルド (計測中の印があれば build_checked は止まる)
git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
#    src などを BUILD にそろえる (取り込んだ先端が BUILD より新しいと run.py が「cfg.BUILD と違う」で止まるため。計測の後に git checkout HEAD -- 同じ道 で戻す)
git checkout 1219e19da7fd93421432ca16f8fd078df542379e -- src python Cargo.toml Cargo.lock pyproject.toml
git status --short -- src python      # 未追跡 (BUILD にないファイル) があれば消す
bash scripts/build_checked.sh
python3 -c "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)"   # この作業木の python/

# 2. HiGHS をそろえる (enomoto-solver ではないので PyPI から入れてよい)
pip install highspy==1.16.1
python3 -c "import importlib.metadata as m; print(m.version('highspy'))"     # 1.16.1

# 2b. PyPI 0.2.1 の venv (rel240e と同じ。wheel は枝 wheels-v021 のもの。PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
[ -x .v021env/bin/python ] || python3 -m venv --system-site-packages .v021env
.v021env/bin/pip install -q --no-index /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
.v021env/bin/pip install -q highspy==1.16.1     # run.py は v021 の腕で PYTHONPATH を外すので、venv にも highspy を入れる (rel240e の README 1 節)
(cd / && /home/user/enomoto_solver/.v021env/bin/python -c "import importlib.metadata as m, enomoto_solver as e, highspy; print(m.version('enomoto-solver'), e.__file__, highspy.Highs().version())")
#   → 0.2.1 <repo>/.v021env/.../enomoto_solver/__init__.py 1.16.1

# 3. 計測の前の確かめ (run.py も始めに回す。OK であること。drop_caches はしない)
bash scripts/preflight.sh

# 4. 計測 (K は分担の番号。2 時間の上限で止まったら同じコマンドで続きから。setsid・nohup は使わない)
pkill -f "run_miplib_benchmark.py --worker-ours"    # 前の回の残り
timeout 6900 python3 analysis/coll2017_20261219/run.py K
#   → analysis/coll2017_20261219/res_sK.jsonl。問題ファイルは MIPLIB のサイト (https://miplib.zib.de/WebData/instances/) から .miplib_cache/ に取る

# 5. 2 時間ごとの途中 push (run.py が止まって計測中の印が消えた後、次の回を始める前に)
python3 analysis/coll2017_20261219/check.py analysis/coll2017_20261219/res_sK.jsonl    # 誤答の候補 0 件であること
git add -f analysis/coll2017_20261219/res_sK.jsonl && git commit -m "coll2017 分担 K の途中 (N/186 回)"
bash scripts/push_checked.sh ccr-1beed81b-ex0uhq      # 取り込みで src が変わったら、1 の src を BUILD にそろえる手順をやり直してから 4 へ
```

- 決まり:
  - 計測中はビルド・push をしない。run.py の印で push_checked・build_checked が止まる。
  - push は push_checked だけ。
  - ソルバーは同時に 1 つ。
  - drop_caches 禁止。
- **誤答の候補** (check.py の BAD) が出たら、その時点で HEAD5 に知らせる。
  - 比べ先 (HiGHS) の誤りは、元の問題に代入して確かめ、REFBAD として分ける。
  - check.py の判定 (相対 1e-6):
    - 正解が opt: 最適と言って値が違う、実行不能と言う、時間切れでも最適値より良い値を持つ。
    - 正解が inf: 解の値を返す。
- crash・killed は誤答ではないが、数を報告に書く。
  - 外から -9 で殺された crash (OOM) は、2 回そろえば確定してやり直さない (run.py)。
  - 上限 + 300 秒で打ち切った killed は、rel240d と同じく時間切れとして数える。
- 終わったら `res_sK.jsonl` を push し、HEAD5 に行の数・誤答の候補の数・crash の数を知らせる。

## 4. 試し (この台、`shards_try.json`・`res_try.jsonl`、版 1219e19da、上限 30 秒)

3 問 × 6 腕。preflight OK。v021 の行の `ver` は `pypi-0.2.1`。

| 問題 | 正解 | def 1T / 4T | v021 1T / 4T | highs 1T / 4T |
|---|---|---|---|---|
| neos-2652786-brda (非零 1690) | opt 4.7925 | 時間切れ / 時間切れ | 時間切れ / 時間切れ | 時間切れ / 時間切れ |
| disctom (非零 30000) | opt −5000 | 最適 1.2 秒 / 1.2 秒 | 最適 1.5 秒 / 0.9 秒 | 時間切れ / 時間切れ |
| stein9inf (非零 54) | inf | 実行不能 0.4 秒 / 0.01 秒 | 0.3 秒 / 2.0 秒 | 0.009 秒 / 0.009 秒 |

- `check.py` は誤答の候補 0 件。
- わざと値を変えた行では、2 件を捕まえた (前の試しの行で):
  - disctom の最適値を −4999 にした行。
  - stein9inf に解を持たせた行。
- HiGHS の状態の名前 ("Time limit reached" など) は、check.py・summ.py が当方の名前にそろえる。
- HiGHS が解なしで返す目的値 inf は、値なしとして扱う。
- `summ.py` も試しの行で動いた。240 問の def/v021 は 1T 0.850・4T 0.872 で、HEAD5 の値と一致した。

## 5. 台と分担 (HEAD5 が割り当て、書き足す)

各台は手順 1 の checkout の代わりに `git worktree add --detach ../es_coll 1219e19da` の別の作業木で回す (HEAD5 の依頼 2026-12-19)。
その作業木の analysis/coll2017_20261219 は古い (2 腕・8 分担・BUILD f7e60cb44) ので、`git checkout <本線の先端> -- analysis/coll2017_20261219 scripts/preflight.sh` で台本だけ先端にそろえ、run.py の版の確かめが def・v021・highs の 3 腕になることを見てから回す (src は 1219e19da のまま)。

| K | 台 | 始め | 終わり |
|---|---|---|---|
| 0 | GGo5 | 12-19 | |
| 1 | FVbj | 12-19 | |
| 2 | Fnaw | 12-19 | |
| 3 | Fcs | 12-19 | |
| 4 | JJTM (Gm3w は highspy の導入が止められたため替え) | 12-19 | |
| 5 | HEQ1 | 12-19 | |
| 6 | Gkoa | 12-19 | |
| 7 | FinV | 12-19 | |
| 8 | Eug | 12-19 | |
| 9 | H7if | 12-19 | |
| 10 | Jhri | 12-19 | |
| 11 | HsTC | 12-19 | |

## 6. 集計 (`summ.py`)

全部そろった後に `python3 analysis/coll2017_20261219/summ.py` で出す。rel240e と同じ指標を、def/v021・def/highs・v021/highs の 3 つの対 × 1T・4T で出す:
- ずらし幾何平均の比 (ずらし 10 秒) と 95% 区間。
- 解けた数、解なし。
- 時間切れの問題の主ギャップ・双対ギャップの平均と勝ち負け。

あわせて次も出す:
- 片方だけ解けた問題、1.25 倍超の遅れ・0.8 倍未満の問題。
- 食い違い: solu との不一致、対の間の不一致。
- 記録の最良より悪い答え。

最後のまとめの表で、各対の collection の値の下に benchmark 240 問の値を並べる:
- def/v021: rel240e (今の既定 1f2b738e2 と 0.2.1)。
- v021/highs: rel240d (どちらもソフトは今回と同じ)。
- def/highs: rel240d (def は 12-11 の b50c32e2b で、今の既定より前)。
  - 参考に、間接の推定も並べる: rel240e の def/v021 × rel240d の v021/highs。
