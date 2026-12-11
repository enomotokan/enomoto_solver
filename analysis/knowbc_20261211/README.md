# 知識の倉庫の読み手 b・c を広く測る (KNOWBC、2026-12-11)

HEAD5 の依頼 (利用者の承認) による計測です。設計と前の粗い計測は analysis/knowstore_20261208/README.md の 13 節 (作者は HEQ1) にあります。
粗い計測 (P58、1T、種 1、60 秒) では、kc 0.980・kb 0.979 でした。ただし仕組みが効いた問題が少なく、揺れの内かもしれないので、組と種を広げて測ります。

## 1. 腕と仕事

| 腕 | 印 |
|---|---|
| base | 既定 (印なし) |
| b | `ENOMOTO_MIP_KNOWREAD=b` (再スタートの子の木の問題に、倉庫の K1 (境界) と K2 (衝突の組) を入れる) |
| c | `ENOMOTO_MIP_KNOWREAD=c` (クリークのカットの表を、問題の衝突の組 + K2 の使える組で作る) |
| bc | `ENOMOTO_MIP_KNOWREAD=bc` (`know::read_has` は値に文字が含まれるかを見るので、b と c の両方が働く) |

| 組 (set) | 問題 | スレッド | 種 | 上限 | 腕 |
|---|---|---|---|---|---|
| p58 | P58 (analysis/cbcimpl_20261029/probs.py) | 1T・4T | 1〜3 | 60 秒 | 4 つ |
| lcgproof | analysis/lcgproof_20261207/picked.json の 19 問 | 4T | 1・2 | 300 秒 | 4 つ |

- 求解は合わせて 1544 回です。見積りは nolcg_20261209 の def の時間で約 14.0 時間 (4 分担で各 3.5 時間ほど) です。
- 版: build 12eb486c7 (枝の先端)。全分担を同じ版で回します。
  - この版で cargo test 509 件が通り、check_default は「全部一致」でした。
- 分担: 同じ問題の仕事は全部 1 つの分担に入れます (同じ (問題, 種) の腕は同じ台で回ります)。腕の順は (問題, 種) ごとにずらします。分担表は plan.py が作ります。
- 各回で、倉庫のまとめの行 (`MIP: KNOW {...}`) と読み手の行 (`MIP: KNOWREAD b: ...`・`MIP: KNOWREAD c: ...`)、再スタートの行を、結果の `know_lines` に残します。

## 2. 回し方 (手伝いの台)

ほかの計測・ビルドとは重ねないでください。ENOMOTO_ の環境変数は外から足さないでください (run.py が全部外します)。

1. 作業木を用意します。本の作業場を使う場合は、fetch・merge したうえで src などを build に合わせます。
   ```
   git fetch origin ccr-1beed81b-ex0uhq && git merge origin/ccr-1beed81b-ex0uhq
   git checkout 12eb486c7 -- src python Cargo.toml Cargo.lock pyproject.toml
   git diff --stat 12eb486c7 -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
   ```
2. highspy を 1.16.1 にします (`pip install highspy==1.16.1`)。
3. ビルドして入れます (`pip install -e .`、いつものやり方で)。続けて `python analysis/protoscreen_20261124/check_default.py` が「全部一致」になることを確かめます。
4. リポジトリの根で、run_in_background・timeout 7200000 で回します。
   ```
   timeout 6900 python analysis/knowbc_20261211/run.py <分担の番号>
   ```
   - 始めに、入っている enomoto_solver の src などが build と同じかを確かめ、違えば止まります。
   - 2 時間の上限で止まったら、同じ版・同じコマンドで続きから回ります。分担は 3.5 時間ほどなので、2 回か 3 回かかります。
5. 終わったら、`analysis/knowbc_20261211/res_s<番号>.jsonl` を `git add -f` してコミットし、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` で push します。
   - push_checked.sh は計測の間は呼ばないでください (ビルドが走ります)。
   - logs/ はコミットしません。
   - 終わったら GU3W (session_01HrNYnGU3WAp2DsxCYWaDQA) に一言ください。答えの食い違い (最適値の不一致) や crash があれば、その時点で GU3W に知らせてください。

分担: 0 GU3W、1 Gw2y、2 Gkoa、3 Ei45。
