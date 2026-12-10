# 今の既定と LCG 全切 (nolcg) の比べ (2026-12-09)

HEAD5 の依頼 (利用者の承認) による計測です。LCG の部品 (専用スレッド・1T の取り分・LINLEARN など) が、今の既定でどれだけ効いているかを、全部切った腕と比べて見ます。

## 1. 腕と仕事

| 腕 | 印 |
|---|---|
| def | 既定 (印なし) |
| nolcg | LCGTHREAD・LCGBANK・LCGBANK_FIX・LCGCONT・LINLEARN を 0 (rel240d の NOLCG と同じ。理由は analysis/rel240d_20261209/README.md 1.1 節) |
| nolin | LINLEARN だけ 0 |
| nothr | LCGTHREAD だけ 0 |

| 組 (set) | 問題 | スレッド | 種 | 上限 | 腕 |
|---|---|---|---|---|---|
| p58 | P58 (analysis/cbcimpl_20261029/probs.py) | 1T・4T | 1・2 | 60 秒 | def・nolcg |
| p58x | P58 | 4T | 1 | 60 秒 | def (p58 と同じ回、重ねて回さない)・nolin・nothr |
| lcgproof | analysis/lcgproof_20261207/picked.json の 19 問 | 4T | 1・2 | 300 秒 | def・nolcg |

求解は合わせて 656 回です。見積りは prelcgdef の D の時間で約 6.5 時間 (4 分担なら各 1.6 時間ほど) です。

- 版: build e9da0d59e (枝の先端、CMIRABS 44cf207ca を含む)。全分担を同じ版で回します。
- 分担: 同じ問題の仕事は全部 1 つの分担に入れます。そのため同じ (問題, 種) の腕は同じ台で回ります。腕の順は (問題, 種) ごとにずらします。分担表は plan.py が作ります。

## 2. 回し方 (手伝いの台)

ほかの計測・ビルドとは重ねないでください。ENOMOTO_ の環境変数は外から足さないでください (run.py が全部外します)。

1. 作業木を用意します。本の作業場を使う場合は fetch・merge したうえで、src などを build に合わせます。
   ```
   git fetch origin ccr-1beed81b-ex0uhq && git merge origin/ccr-1beed81b-ex0uhq
   git checkout e9da0d59e -- src python Cargo.toml Cargo.lock pyproject.toml
   git diff --stat e9da0d59e -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
   ```
2. ビルドして入れます (`pip install -e .`、いつものやり方で)。続けて `python analysis/protoscreen_20261124/check_default.py` が「全部一致」になることを確かめます。
3. リポジトリの根で、run_in_background・timeout 7200000 で回します。
   ```
   timeout 6900 python analysis/nolcg_20261209/run.py <分担の番号>
   ```
   始めに、入っている enomoto_solver の src などが build と同じかを確かめ、違えば止まります。上限で止まったら同じコマンドで続きから回ります。
4. 終わったら `analysis/nolcg_20261209/res_s<番号>.jsonl` を `git add -f` してコミットし、`scripts/push_checked.sh` で push します。Gzru (session_01HrNYnGzrukfBr37vsqSB2g) に一言ください。logs/ はコミットしません。答えの食い違い (最適値の不一致) や crash があれば、その時点で Gzru と HEAD5 に知らせてください。
