# PARSCALE: 1T → 4T の伸びを削る元の内訳の診断 (2026-12-11)

HEAD5 の依頼 (利用者の承認) による診断です。解き方は変えません。

## 0. 背景

- nolcg_20261209 の P58 (種 1・2、60 秒) で、1T → 4T の伸びは 1.25 倍 (1T で 10 秒以上の 66 組だけなら 1.44 倍)。LCG の有無で変わらない。
- analysis/parpapers_20261204/README.md §5 の整理どおり、伸びを削る元を 4 つに分ける。

| 元 | 中身 |
|---|---|
| ① 1 本で進む部分 | 前処理・根の LP・根のカット・木の始まりまでの実時間が全体に占める割合 |
| ② ノード 1 個あたりの遅れ | 4T の木のスレッドのノード 1 個あたりの時間を、1T と比べる |
| ③ 探索の重複 | 4T の木のノード数の和 ÷ 1T のノード数 (解けた組で) |
| ④ 待ち | 木のスレッドが溜め場の空き・錠・同期で待った時間の割合 |

- LCG の専用スレッドが閉じた・効いた割合も並べる。

## 1. 計測

| 組 (set) | 問題 | スレッド | 種 | 上限 |
|---|---|---|---|---|
| p58 | P58 (analysis/cbcimpl_20261029/probs.py) | 1T・4T | 1〜3 | 60 秒 |
| lcgproof | analysis/lcgproof_20261207/picked.json の 19 問 | 1T・4T | 1・2 | 300 秒 |

- 腕は既定だけ。424 回。
- 版: build 4e1f6cf54 (枝の先端)。全分担を同じ版で回す。check_default は全部一致。
- 分担: 同じ問題の仕事は全部 1 つの分担に入れる。同じ (問題, 種) の 1T・4T は同じ台で回る。分担表は `plan.py` が作る (`shards.json`、4 分担、見積り各 1.6 時間)。
- 診断 (足したコードはない。既存の印だけを使う):
  - `ENOMOTO_PROF_TREE_PAR=1`: 終わりに TREEPAR の行を出す。
    - 全体の行: 全体の秒・木の始まり・従の始まり。
    - スレッドごとの行: 準備・最初のノード・終わり・待ち (回数・錠・眠り)・同期・LNS・ノード数・最初の LP の種類。
    - 数えるだけで、解き方は変えない (作り置きの印で読む)。
  - `ENOMOTO_MIP_LOG=1`:
    - TRSTAT の木の始まり。
    - LCGTHREAD の JSON (`lcg_secs`・`closed_at` など)。
    - 木のスレッドの受け渡しの行。
    - 終わりのノードの行と TICKS。

## 2. 回し方 (手伝いの台)

ほかの計測・ビルドとは重ねないでください。ENOMOTO_ の環境変数は外から足さないでください (run.py が全部外して付け直します)。highspy は 1.16.1 (この計測は HiGHS を使いません)。

1. 作業木を build に合わせます (src・python・Cargo.toml・Cargo.lock・pyproject.toml が 4e1f6cf54 と同じであること)。
   ```
   git fetch origin ccr-1beed81b-ex0uhq && git worktree add ~/wt_ps 4e1f6cf54
   ```
2. ビルドして入れます (`pip install -e . --no-build-isolation --no-deps` など、いつものやり方で。PyPI から enomoto-solver を入れない)。続けて `python analysis/protoscreen_20261124/check_default.py` が「全部一致」になることを確かめます。
3. 分担表のある作業木 (枝の先端) の根で、run_in_background・timeout 7200000 で回します。
   ```
   timeout 6900 python3 analysis/parscale_20261211/run.py <分担の番号> analysis/parscale_20261211/shards.json analysis/parscale_20261211/res_s<分担の番号>.jsonl
   ```
   始めに、入っている enomoto_solver の src などが build と同じかを確かめ、違えば止まります。上限で止まったら、同じコマンドで続きから回ります。
4. 終わったら `analysis/parscale_20261211/res_s<番号>.jsonl` をコミットし、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq analysis/parscale_20261211/res_s<番号>.jsonl` で push します。J4XT に一言ください。答えの食い違い (1T と 4T の最適値の不一致) や crash があれば、その時点で J4XT と HEAD5 に知らせてください。
