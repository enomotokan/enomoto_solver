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
