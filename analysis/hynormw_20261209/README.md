# HYNORM の広げた計測 (2026-12-09、取りまとめ GATE = JhRi)

親 (HEAD5) の依頼。`ENOMOTO_MIP_HYNORM=1` (analysis/lcgtree_20261209 の 2.3 節) を、問題を広げて 1T・4T、種 1〜3、120 秒で既定と比べる。
区間が 1 を下回るか、負ける問題の型があるかを見る。既定化は利用者の判断 (案として出す)。

- 問題 (99): lcgtree の 71 問 (lcgproof 19 + P50 + neos-957323・bnatt400) + rel240c (analysis/rel240c_20261204) で既定の 1T が
  60〜600 秒で解けた問題のうち重ならない 28 問。`plan.py 4` → `shards.json` (問題ごとに def・norm × 種 1〜3 × {1T, 4T} の 12 回を同じ分担で回すので、
  台の速さの違いは比に入らない。見積り各約 6.3 時間)。
- **BUILD = 2ca459bcc** (cargo test 493 通過、check_default 一致)。`runw.sh` が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる。

| 分担 | 台 |
|---|---|
| 0 | 1beed (KDx、Gzru から付け替え) |
| 1 | Fd1i (FVbj から付け替え) |
| 2 | Gm3w (Fd1i から付け替え) |
| 3 | GATE (JhRi) |

misc07・rout・bnatt400 の 1T の振れは、GATE が種 4〜8 を足して確かめる (`res_wx_t1.jsonl`)。

## 各台 (分担 K) の手順

```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる。fuzz・ビルドも計測の間は止める
# 2. 作業木を作り BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_hynormw FETCH_HEAD      # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_hynormw
git diff --stat 2ca459bcc -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること (空でなければ git checkout 2ca459bcc -- src python Cargo.toml Cargo.lock pyproject.toml)
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache       # 問題のファイルを使い回す (なければ自動で取る)
# 3. ビルドと確かめ (PyPI からは入れない)
env -u RUSTFLAGS -u CARGO_TARGET_DIR maturin build --release && pip install -q --force-reinstall --no-deps $(ls -t target/wheels/*.whl | head -1)
python analysis/protoscreen_20261124/check_default.py           # 「全部一致」(qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)
# 4. 計測 (run_in_background、timeout 7200000。2 時間の上限で止まったら同じコマンドで続きから)
bash analysis/hynormw_20261209/runw.sh K
# 5. 終わったら結果を本の作業場へ写して commit・push (計測の後で)
cp analysis/lcgtree_20261209/res_wK_t1.jsonl analysis/lcgtree_20261209/res_wK_t4.jsonl /home/user/enomoto_solver/analysis/lcgtree_20261209/
cd /home/user/enomoto_solver && git add -f analysis/lcgtree_20261209/res_wK_t*.jsonl && git commit -m "hynormw: 分担 K の結果" && bash scripts/push_checked.sh ccr-1beed81b-ex0uhq
```
集計: `cat res_w?_t1.jsonl > res_wall_t1.jsonl` (4T も同じ) にして `python analysis/lcgtree_20261209/summ.py wall_t1`。

## LCGACT の 4T の計測 (親の追加、利用者の承認)

1T では LCG の活動度を置ける区切りが少ない (71 問で 120 回) ので、LCG のスレッドが動く 4T で測る。腕: def・actc (`LCGACT=c`)・act (`LCGACT=s`)
(cr は 1T で一番悪かったので外す)。P58 は 4T・種 1,2・60 秒、lcgproof 19 問 (lcgdup の picked.json) は 4T・種 1,2・300 秒。版は HYNORM と同じ BUILD。
`plan_act.py 4` → `shards_act.json` (見積り各約 2 時間、問題ごとの 6 回は同じ分担)。手順は上と同じ作業木で、計測だけ
`bash analysis/hynormw_20261209/runa.sh K` (結果は `res_aK_p.jsonl`・`res_aK_l.jsonl`)。活動度を置いた区切りの数は各行の `lcgtree` の `lcgact_sets` (スレッドごと)。

| 分担 | 台 |
|---|---|
| a0 | Gzru |
| a1 | Gzru (a0 の後、a0・a1 はコマンドで直接渡した) |
| a2 | GATE (JhRi、HYNORM 分担 3 の後) |
| a3 | Gm3w (HYNORM 分担 2 の後、コマンドで直接渡した) |

## 結果: HYNORM の広げた計測 (99 問、種 1〜3、120 秒、版 2ca459bcc、4 分担そろい)

分担 0 は 1beed、1 は Fd1i、2 は Gm3w (`cargo build` した .so を作業木の python に写し `PYTHONPATH` で読む形、check_default 一致を確かめた)、
3 は GATE。どの分担も crash 0、同じ問題の最適値の食い違い 0 (bnatt500 は infeasible が正しい)。集計は
`for k in 0 1 2 3; do cat res_w${k}_t1.jsonl; done > res_wall_t1.jsonl` (4T も同じ) → `summ.py wall_t1`。

| | 比 [95% 区間] | 解けた (def → norm) | ノード比 |
|---|---|---|---|
| 1T | 0.990 [0.963, 1.018] | 177 → 171 | 0.977 |
| 4T | 0.988 [0.962, 1.015] | 208 → 209 | 0.940 |

- 区間はどちらも 1 をまたぐ。1T では解けた数が 6 減る (30n20b8 が 3 つの種とも def だけ解け、ns1116954 も 2 つ)。粗い計測 (71 問・60 秒) の
  0.98 は、問題を広げて 120 秒にすると 0.99 に縮んだ。
- 問題ごと (1T・4T の全部の回、両方打ち切りの回を除く幾何平均) で負けが続く: 30n20b8 1.44、neos859080 1.42、supportcase33 1.42、markshare_4_0 1.30、
  ns1116954 1.27、fastxgemm-n2r6s0t2 1.25、neos-631710 1.25、swath1 1.23。勝ちが続く: glass4 0.41、neos-3046615-murg 0.57、10teams 0.63、
  swath3 0.67、lectsched-5-obj 0.73、neos-3083819-nubu 0.76、mcsched 0.76、physiciansched6-2 0.81、h80x6320d 0.82。
  負ける型ははっきりしない (目的の係数が少数の列にしかない問題 (30n20b8・markshare・swath1) で、擬似費用の平均が小さく比べ方が変わる形が考えられるが未確認)。
- misc07・rout・bnatt400 の 1T を種 4〜8 で足した (`res_wx_t1.jsonl`): 15 組で 1.014 [0.809, 1.270]。misc07 は 0.56〜2.10、rout は 0.53〜1.90 と
  種で大きく振れ、bnatt400 は 1.30・1.34 (r3t1 の 1.13〜1.50 と同じ向き)。
- 案: 既定化しない (中立)。
