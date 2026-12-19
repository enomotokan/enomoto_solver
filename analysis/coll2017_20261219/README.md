# coll2017: MIPLIB 2017 collection の benchmark 以外の 372 問で、今の既定と HiGHS 1.16.1 を比べる (利用者の依頼・HEAD5 2026-12-19、FKBv)

- 腕: `def_t1`・`def_t4` (今の既定、版は `cfg.BUILD`) と `highs_t1`・`highs_t4` (highspy 1.16.1、rel240d の highs 腕と同じ設定: threads、mip_rel_gap = 0)。
- 種 1、600 秒、372 問 (`problems.json` の `all`)。
  - 8 分担 (`shards.json`、`plan.py 8`)、1488 回。
  - 見積りは各分担 19.5〜19.9 時間 (2 節)。
  - 同じ問題の 4 腕は同じ分担 = 同じ台で続けて回す。
- 台本は analysis/rel240e_20261218 の写し:
  - `run.py`: 計測中の印の文だけを変えた。
  - `plan.py`: 見積りを MIPLIB の状態ごとの平均にした。
  - `cfg.py`: 腕を def と highs にした。
  - 新しく足したもの:
    - 選定の `select.py`。
    - 正解の値との照合の `check.py`。
- プレフライト・計測中の印・台の識別の記録・2 時間の上限ごとの回し直しは rel240e と同じ。
- 版 `cfg.BUILD` = `f7e60cb4407f42f1e4fa57a0cab78beec75a5740` (2026-12-19 の先端)。
  - binpack の既定化 (0930a4e93) の後、release030 の台本まで。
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

| 状態 | def_t1 | def_t4 | highs_t1 | highs_t4 | 1 問 4 腕 | 出どころの問題の数 |
|---|---:|---:|---:|---:|---:|---:|
| easy | 393 秒 | 337 | 397 | 378 | 1505 秒 | 234 |
| hard | 604 | 603 | 608 | 610 | 2425 | 5 |

- 合計 157 時間 → 8 分担で各 19.5〜19.9 時間 (速さ 1 の台。2 時間ごとの回し直しの手間は入れていない)。
- benchmark は「解くのに手応えのある」問題として選ばれた集まり。collection の easy にはもっと易しい問題が多いはずなので、実際は見積りより短くなる見込み。
- **足りないときの案**:
  - **1T だけにする**: `plan.py 8 --arms4=` で 744 回、各 10.2〜10.4 時間。
  - **台を増やす**: 10 台なら各約 15.7 時間。
  - **見積りより遅れた分担**: rel240c と同じ手伝い (`takeover.json` と `--tail`) で、終わりの組を空いた台に渡す。

## 3. 各台の手順 (リポジトリの根から)

```
# 1. 取り込みとビルド (計測中の印があれば build_checked は止まる)
git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD
#    src などを BUILD にそろえる (取り込んだ先端が BUILD より新しいと run.py が「cfg.BUILD と違う」で止まるため。計測の後に git checkout HEAD -- 同じ道 で戻す)
git checkout f7e60cb4407f42f1e4fa57a0cab78beec75a5740 -- src python Cargo.toml Cargo.lock pyproject.toml
git status --short -- src python      # 未追跡 (BUILD にないファイル) があれば消す
bash scripts/build_checked.sh
python3 -c "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)"   # この作業木の python/

# 2. HiGHS をそろえる (enomoto-solver ではないので PyPI から入れてよい)
pip install highspy==1.16.1
python3 -c "import importlib.metadata as m; print(m.version('highspy'))"     # 1.16.1

# 3. 計測の前の確かめ (run.py も始めに回す。OK であること。drop_caches はしない)
bash scripts/preflight.sh

# 4. 計測 (K は分担の番号。2 時間の上限で止まったら同じコマンドで続きから。setsid・nohup は使わない)
pkill -f "run_miplib_benchmark.py --worker-ours"    # 前の回の残り
timeout 6900 python3 analysis/coll2017_20261219/run.py K
#   → analysis/coll2017_20261219/res_sK.jsonl。問題ファイルは MIPLIB のサイト (https://miplib.zib.de/WebData/instances/) から .miplib_cache/ に取る

# 5. 2 時間ごとの途中 push (run.py が止まって計測中の印が消えた後、次の回を始める前に)
python3 analysis/coll2017_20261219/check.py analysis/coll2017_20261219/res_sK.jsonl    # 誤答の候補 0 件であること
git add -f analysis/coll2017_20261219/res_sK.jsonl && git commit -m "coll2017 分担 K の途中 (N/188 回)"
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

## 4. 試し (この台、`shards_try.json`・`res_try.jsonl`、版 f7e60cb44、上限 30 秒)

3 問 × 4 腕。preflight OK。

| 問題 | 正解 | def_t1 | def_t4 | highs_t1 | highs_t4 |
|---|---|---|---|---|---|
| neos-2652786-brda (非零 1690) | opt 4.7925 | 時間切れ (6.632) | 時間切れ | 時間切れ | 時間切れ |
| disctom (非零 30000) | opt −5000 | 最適 1.3 秒 | 最適 1.3 秒 | 時間切れ | 時間切れ |
| stein9inf (非零 54) | inf | 実行不能 0.4 秒 | 0.01 秒 | 0.009 秒 | 0.008 秒 |

- `check.py` は誤答の候補 0 件。
- わざと値を変えた行では、2 件を捕まえた:
  - disctom の最適値を −4999 にした行。
  - stein9inf に解を持たせた行。
- HiGHS の状態の名前 ("Time limit reached" など) は、check.py が当方の名前にそろえる。
- HiGHS が解なしで返す目的値 inf は、値なしとして扱う。

## 5. 台と分担 (HEAD5 が割り当て、書き足す)

| K | 台 | 始め | 終わり |
|---|---|---|---|
| 0 | | | |
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |
| 6 | | | |
| 7 | | | |

## 6. 集計

全部そろった後に、rel240d の summ.py と同じ表で集計する:
- ずらし幾何平均の比と区間。
- 解けた数、解なし。
- 時間切れの主・双対ギャップの勝ち負け。
- check.py の誤答の候補。
