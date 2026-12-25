# vsold: HiGHS との比べに使った版と今の先端を直接比べる (利用者の問い・HEAD5 の依頼 2026-12-25、Ei45)

## 0. 何を比べるか
- 腕は 2 つで、どちらも印なしの既定 (ENOMOTO_ の環境変数は、台本が付ける種・スレッド数・ログだけ)。
  - **A** = `a705edf3b944c59bbdbe1f1f83879a61677c14b6`: HiGHS との並べた比べ (analysis/sidebyside_20261224 の cfg.py の BUILD) の版。作業木 `../es_vsA`。
  - **B** = `2743ffef56bbd5647b94395af6a21872f84f9013`: カットの値 11 個まで入った先端。作業木 `../es_vsB`。
- ビルドは両方同じ形: `git worktree add --detach <作業木> <版>` → その中で `cargo build --release` (Cargo.toml の release の LTO のまま、PGO なし。sidebyside の A と同じ作り方) →
  `target/release/lib_core.so` を `<作業木>/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so` に写す (作業木では pip install -e はしない)。
  run.py は始めに、作業木の版と、.so が build と同じかを確かめる。
- ハーネス `scripts/run_miplib_benchmark.py` は A と B で同じ中身 (差分なし)。各腕は自分の作業木のものを使う。
- P58 (`analysis/rowsymh_20261210/p58.txt`) の 58 問、300 秒。1T は種 1・2 (232 本)。4T は別の台で種 1・2 (232 本)。
- 同じ (問題, 種) の 2 腕は続けて直列に解く。先に走らせる腕は、問題の番号 + 種の偶奇で入れ替える (mkjobs.py)。
- 最大 RSS (VmHWM を 0.5 秒おきに読む) を `max_rss_mb` に記録する。DET1T・DYNCOUNT は付けない。OPENBLAS_NUM_THREADS=1。

## 1. 回し方 (リポジトリの根から。計測中は build・test・push をしない。2 時間以内ごとに、2 腕のそろった所で止めて push)
```
python3 analysis/vsold_20261225/mkjobs.py 1 1,2     # jobs_t1_s1.json・jobs_t1_s2.json (各 116 本、作ってある)
python3 analysis/vsold_20261225/mkjobs.py 4 1,2     # jobs_t4_s1.json・jobs_t4_s2.json (各 116 本、作ってある)
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t1_s1.json analysis/vsold_20261225/res_t1.jsonl
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t1_s2.json analysis/vsold_20261225/res_t1.jsonl
# 4T (別の台): 作業木を上の形で作り、必要なら WT_A=<A の作業木> WT_B=<B の作業木> を付けて
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t4_s1.json analysis/vsold_20261225/res_t4.jsonl
python3 analysis/vsold_20261225/run.py analysis/vsold_20261225/jobs_t4_s2.json analysis/vsold_20261225/res_t4.jsonl
```
止まっても同じコマンドで続きから回る (札・問題・種で重なりを見る)。ログは `logs/` (git には入れない)。

## 2. 集計
`python3 analysis/vsold_20261225/summ.py analysis/vsold_20261225/res_t1.jsonl` (B / A の (秒+10) の比、同じ道筋 = 1 の比、解けた数、落ち・食い違い、大きく動いた問題、最大 RSS)。

## 3. 結果
(回している途中)

### 3.2 4T の種 1・2 (232 本、種 1 は XWs5、種 2 は GGo5 の台)
集計: `python3 analysis/vsold_20261225/summ.py analysis/vsold_20261225/res_t4_s1_XWs5.jsonl analysis/vsold_20261225/res_t4_s2_GGo5.jsonl`

| 種 | 比 B/A | mc11・timtab1・noswot 抜き | 解けた数 (A → B) |
|---|---|---|---|
| 1 | 0.999 [0.955, 1.048] (58 問) | 0.989 [0.947, 1.036] (55 問) | 種 1 51 → 50 |
| 2 | 0.960 [0.920, 1.000] (58 問) | 0.967 [0.928, 1.006] (55 問) | 種 2 51 → 51 |
| 1・2 | 0.979 [0.949, 1.010] (58 問) | 0.978 [0.951, 1.009] (55 問) | 種 1 51 → 50、種 2 51 → 51 |

4T では「同じ道筋 = 1」の比は「そのまま」と同じ (summ.py は 1T だけで同じ道筋を見る)。落ち・目的値の食い違いはどちらの種も 0。

動きの大きい問題 (秒 (ノード数)、A → B、* は時間切れ):

| 問題 | 種 1 | 種 2 |
|---|---|---|
| neos5 | 34.6 (228237) → 61.8 (350683) | 31.7 (205761) → 55.1 (312393) |
| physiciansched6-2 | 11.9 (0) → 33.9 (112) | 40.1 (0) → 19.2 (0) |
| gen-ip054 | 185.8 (1963639) → 300* (4111024) | 237.1 (2630690) → 187.4 (2234642) |
| mas74 | 151.0 (1401188) → 158.8 (1461465) | 117.8 (1218973) → 197.0 (1869782) |
| noswot | 6.2 (15407) → 14.5 (53593) | 7.0 (23843) → 8.0 (28801) |
| swath1 | 34.1 (1685) → 18.1 (231) | 16.0 (175) → 13.2 (149) |

neos5 だけが 2 種とも B で遅い (ノード数も約 1.5 倍)。揺れか退行かは種 3〜10 (`jobs_t4_slow_XWs5.json`、neos5・gen-ip054・physiciansched6-2・mas74) で確かめる。

### 3.3 4T で遅かった問題の確かめ (種 3〜10、XWs5、64 本)
`res_t4_slow_XWs5.jsonl`、集計 `slow.py` → `ana_t4_slow_XWs5.txt`。比は B/A、種で引き直す 95% 区間。落ち・食い違いは 0。

| 問題 | 秒 + 10 | ノード数 (両方解けた組) | ノード/秒 |
|---|---|---|---|
| neos5 | **1.230 [1.041, 1.456]** | 1.213 [1.027, 1.423] | 0.936 [0.870, 1.019] |
| gen-ip054 | 0.906 [0.702, 1.126] | 0.876 [0.606, 1.252] (6 組) | 1.013 [0.962, 1.077] |
| mas74 | 1.065 [0.940, 1.202] | 1.059 [0.915, 1.224] | 0.989 [0.956, 1.026] |
| physiciansched6-2 | 0.858 [0.659, 1.135] | ほぼ根で終わる | — |

- neos5 だけ下端が 1 を越える。遅れは主にノード数の増え。種 1・2 の 1.6 より小さい (遅かったので選んだ問題なので、種 1・2 は大きめに出ている)。
- 前の記録 (analysis/dynparam_20261223/neos5_4t) では、束 RMB5 の `t` による遅れが 1.17 (種 5〜8)・1.33 (種 1〜4) で、大きさはこれと合う。
- 既定を 1 つずつ前に戻す切り分けは `jobs_t4_neos5sw_XWs5.json` (差の大きかった種 3・7・8・9 × 2 回、A と既定の B も回し直して基準にする)。
