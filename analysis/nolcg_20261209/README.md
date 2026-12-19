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

## 3. 結果 (2026-12-10、4 分担そろい、HEAD5 へ報告済み)

分担 0 (Gm3w、res_s0 178 行、5003abcba)・1 (1beed、res_s1 192 行、b73c3474a)・2 (Fd1i、res_s2 178 行、1a48f9a9f)・3 (FVbj、res_s3 166 行、6af28f984)。全行 build e9da0d59e。`python analysis/nolcg_20261209/summ.py` で集計した。

- crash 0。同じ問題での腕どうしの最適値の食い違い 0。
- infeasible は neos859080 (def・nolcg、4T) と bnatt500。どちらも MIPLIB で infeasible とされている問題で、正しい判定。

比は nolcg / def で、(秒+1) の幾何平均の比 (時間切れは制限時間として数える)。区間は問題の単位でのブートストラップ (2000 回) の 95% 区間。

| 集合 | 組 | 解けた数 def / nolcg | 比 [95% 区間] |
|---|---|---|---|
| P58 1T 60 秒 | 116 | 81 / 81 | 1.004 [0.996, 1.015] |
| P58 4T 60 秒 | 116 | 95 / 93 | 0.984 [0.947, 1.026] |
| lcgproof 4T 300 秒 | 38 | 24 / 22 | 1.759 [1.086, 3.016] |

大きく勝つ・負ける問題 (nolcg / def):
- P58 1T: 速くなる mas76 0.94・neos-827175 0.95・swath1 0.95。遅くなる noswot 1.25・rout 1.09・p200x1188c 1.07。
- P58 4T: 速くなる timtab1 0.65・qnet1 0.73・10teams 0.74・neos5 0.78。遅くなる 30n20b8 1.90・nu25-pr12 1.64・noswot 1.43・physiciansched6-2 1.17。
- lcgproof 4T: 速くなる wachplan 0.62・mas74 0.67・neos5 0.84。遅くなる net12 26.0・chromaticindex1024-7 15.2・chromaticindex512-7 10.7・bnatt500 7.7・ns1208400 5.7。

部品ごとの寄与の目安 (P58 4T・種 1、58 組):

| 腕 / def | 解けた数 | 比 [95% 区間] |
|---|---|---|
| nolin (LINLEARN だけ 0) | 47 / 47 | 0.997 [0.934, 1.055] |
| nothr (LCGTHREAD だけ 0) | 47 / 47 | 0.998 [0.935, 1.060] |
| nolcg (5 つとも 0) | 46 / 47 | 0.988 [0.941, 1.037] |

- 30n20b8・nu25-pr12・noswot は、どの部品を切っても 1.5〜1.9 倍遅くなる。neos-911970 と rout は、どれを切っても速くなる。
- 結論: P58 では、LCG の利益も害も区間の中に収まる。lcgproof では、LCG を切ると約 1.76 倍遅くなり、区間の下限も 1 を超える。nolcg を既定にする根拠はなく、今の既定を保つ。
