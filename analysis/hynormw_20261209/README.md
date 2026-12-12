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

## 結果: LCGACT の 4T (版 2ca459bcc、4 分担そろい)

分担 a0・a1 は Gzru、a2 は GATE、a3 は Gm3w。crash 0、同じ問題の最適値の食い違い 0。集計は `cat res_a[0-3]_p.jsonl > res_aall_p.jsonl` → `summ.py aall_p`
(lcgproof は `_l`)。

| 条件 | act (`LCGACT=s`) | actc (`LCGACT=c`) |
|---|---|---|
| P58・4T・種 1,2・60 秒 (58 問 × 2 = 116 組) | 0.995 [0.963, 1.028]、解けた 96 → 96、ノード 1.09 | 1.015 [0.986, 1.045]、96 → 96、ノード 1.10 |
| lcgproof 19 問・4T・種 1,2・300 秒 (38 組) | 1.052 [1.007, 1.100]、解けた 25 → 24、ノード 1.10 | 0.972 [0.925, 1.022]、25 → 24、ノード 0.98 |

- 活動度を置いた区切りの数 (行の `lcgtree` の `lcgact_sets` の和、def は 0): P58 で act 1579 (回あたり 13.6、0 の回 42/116)、actc 2857 (24.6、43/116)。
  lcgproof で act 635 (16.7、10/38)、actc 574 (15.1、10/38)。1T (71 問で 120 回あまり) よりずっと多く、4T では活動度が分枝に届いている。
- 片方だけ解けた回は wachplan の種 1 だけ (def は解け、act・actc とも打ち切り)。
- lcgproof の act は区間が 1 を上回る (負け): noswot 1.55、misc07 1.42、wachplan 1.34、neos-2978193-inde 1.26〜1.30。actc は同じ問題で逆に速い
  (noswot 0.66、misc07 0.75、neos-2978193-inde 0.68〜0.80) が、区間は 1 をまたぐ。P58 では actc が少し遅い (mc11 2.40、30n20b8 1.5、neos-911970 1.3〜1.7)。
- 案: 既定化しない。actc は証明の要る問題で 0.97 と見込みはあるが、P58 で 1.015 と少し負け、どちらも区間が 1 をまたぐ (中立以上とは言えない)。
  act (別の項、重み 0.01) は lcgproof で負けるので見送り。

## 結果: HYNORM の負ける原因 (版 db68604ec 以降、GATE)

### 1. 部品の切り分け (`res_hs_t1`・`res_hs_t4` (analysis/lcgtree_20261209)、種 1〜3・120 秒)

文字 `p` (擬似費用の項)・`c` (打ち切りの項)・`i` (推論・衝突の項) を 1 つずつ付けた。def との比 (問題ごとの幾何平均):

| 問題 | norm (全部) | p | c | i |
|---|---|---|---|---|
| 30n20b8 (1T) | 1.80 | 1.80 | 1.01 | 1.02 |
| markshare_4_0 (1T) | 1.47 | 1.66 | 1.04 | 1.06 |
| swath1 (1T) | 1.62 | 1.62 | 1.00 | 1.01 |
| neos859080 (1T) | 1.46 | 1.43 | 1.00 | 0.98 |
| ns1116954 (1T) | 1.02 | 1.04 | 0.76 | 0.78 |
| 10teams (1T) | 0.61 | 0.61 | 0.99 | 0.99 |
| neos-3046615-murg (1T) | 0.48 | 0.60 | 0.71 | 0.98 |
| supportcase33 (4T) | 1.17 | 1.17 | 0.86 | 1.00 |
| fastxgemm-n2r6s0t2 (4T) | 2.08 | 1.80 | 1.43 | 1.17 |

負けも勝ちも `p` だけで出る (fastxgemm はどの設定でも種 3 だけ 2〜5 倍で、揺れが大きい)。

### 2. 分枝の変わり方 (`diag.py`・`diag_summ.py`、`diag_s3.jsonl`、1T・種 3)

`p` をさらに分けた: `e` (向きの値の下限を平均の 1e-6 倍にするだけ)、`f` (平均の下限 0.1 をやめ、観測のない向きは他方の平均、両方なければ項を 0)、
`g` (平均は今のまま、下限 0.1 だけやめる)、`h` (観測のない向きの平均を他方の平均にするだけ、見積りと正規化の両方で)。
`ENOMOTO_MIP_SBTRACE=500` で始めの分枝の列の並びを、`ENOMOTO_MIP_HYDIAG=1` で点数の項の内訳を取った。

- `e` は 30n20b8・markshare・swath1・murg で def と全く同じ道筋 (原因ではない)。
- `f` は 30n20b8・markshare・swath1・murg・10teams で最初の分枝から def と食い違う。
- swath1・murg は def でも下限 0.1 がほとんど効かない (効いた呼び出し 0.2%・0%)。`g`・`h` はどちらも def と同じ道筋 → 食い違いは
  「両向きとも観測のない間は擬似費用の項を 0 にする」ことから来る (根では全部の候補がそうで、強分岐を試す候補の並び (今は小数部の積の順) が崩れる)。
  swath1 の負け (`f` 37 秒 / def 25 秒) も murg の勝ち (35 / 75) もここから。30n20b8 は `f` で打ち切り、`g` (96 秒) より悪い。
- 下限 0.1 を外す (`g`) 害: def で下限の効く呼び出しが多い問題 (markshare 93%、10teams 92%: 平均の利得が 0.1 未満で、目的の手がかりが乏しい) で、
  擬似費用の項が推論の項を押しのける。markshare 9.3 → 15.3 秒 (ノード 27 万 → 43 万、始めの 273 分枝は同じで後で分かれる)、10teams 11 → 70 秒、
  30n20b8 70 → 96 秒。markshare は目的の係数が少数の列 (余裕変数) にしかない問題。
- 片向きだけ観測のないときの扱い (`h`) は 5 問で def と同じ道筋 (原因ではない)。
- 同じ道筋 (murg の def と `g`・`h`、ノード 77050) で時間が 58〜75 秒と振れる (1 回ずつの時間の揺れも大きい)。

### 3. 直し方の案と粗い確かめ

擬似費用の項は今の形のまま (正規化の平均は候補の見積りと同じ平均。下限 0.1 は今の値で、新しい閾値は足さない) にし、打ち切り・推論・衝突だけを
そろえる `HYNORM=ci` (`normci`) を、負ける問題・勝つ問題で確かめた (def は 1 節の行を使う。既定の道筋は check_default で基準と同じ):

| | norm | normp | normci |
|---|---|---|---|
| 1T 8 問 × 3 種 | 1.082、解けた 18 → 16 | 1.123、18 → 17 | 1.006、18 → 18 |
| 4T 4 問 × 3 種 (glass4 を足した) | 1.343、8 → 6 | 1.070、8 → 6 | 1.002、8 → 8 |

- normci の問題ごと: 30n20b8 1.04、swath1 1.02、neos859080 0.95、markshare 1.15、ns1116954 1.06、supportcase33 1.04、fastxgemm 1.41 (揺れ)、
  10teams 1.01、murg 0.84、glass4 (4T) 0.71。負けは消えるが、10teams・murg の勝ちも多くは消える (それは `p` の「根の並びが変わる」から来ていた)。

## HYNORM=ci (normci) の広げた計測 (親の依頼・利用者の承認、2026-12-10)

問題・分担・手順は HYNORM の広げた計測と同じ (`shards.json`)。違いは次の 3 つ:
- **BUILD = 6c7a4fddf** (cargo test 502 通過、check_default 一致)。前回の 2ca459bcc の後に既定の道筋を変える変更 (8f3f7f02f、ORBGRP の既定 m) が
  入ったので、def も回し直す (前回の res_w* は使わない)。
- 手順の 2 の確かめは `git diff --stat 6c7a4fddf -- src python Cargo.toml Cargo.lock pyproject.toml` (空でなければ `git checkout 6c7a4fddf -- …`)。
- 計測は `bash analysis/hynormw_20261209/runci.sh K` (腕 def・normci、結果は analysis/lcgtree_20261209/`res_ciK_t1.jsonl`・`res_ciK_t4.jsonl`)。

| 分担 | 台 |
|---|---|
| 0 | Gzru (ほかの計測の後、15 時 UTC ごろから) |
| 1 | GATE (JhRi、分担 3 の後) |
| 2 | HNG2 (IBCARRY の後、09 時 UTC ごろから) |
| 3 | GATE (JhRi) |

(KDx・Fd1i・Gm3w・Gzru・FVbj は 12-10 の時点でほかの計測の予定が続いていたので、空く順に予約した。HNG2 に一度頼んだが、親の方針変更で始める前に戻ってきた)

### 結果 (4 分担そろい、版 6c7a4fddf、def も回し直し)

分担 0 は Gzru、1・3 は GATE、2 は HNG2。どの分担も crash 0、同じ問題の最適値の食い違い 0。集計は
`cat res_ci[0-3]_t1.jsonl > res_ciall_t1.jsonl` (4T も同じ) → `summ.py ciall_t1`。

| | 比 [95% 区間] (297 組) | 解けた | ノード比 | (参考) 前回の norm (全部、版 2ca459bcc) |
|---|---|---|---|---|
| 1T | 0.989 [0.973, 1.005] | 170 → 170 | 0.983 | 0.990 [0.963, 1.018]、177 → 171 |
| 4T | 1.006 [0.979, 1.035] | 205 → 204 | 1.002 | 0.988 [0.962, 1.015]、208 → 209 |

- 1T の解けた数の減り (norm の 6) は消えた (片方だけ解けた回は def 側 3・normci 側 3)。区間はどちらも 1 をまたぐ。
- 負けが続くのは lectsched-5-obj (1T 2.55・2.01、4T 1.34・2.10、def だけ解けた回が 1T 2・4T 1)。norm (全部) では勝ち (0.73) だった問題で、
  c・i だけにすると負ける (擬似費用の項を変えないと、打ち切り・推論の項の重みが変わる分だけ効く形と考えられるが未確認)。
- 前回の負け (30n20b8・swath1・neos859080・supportcase33) は normci で 1 前後か揺れの範囲 (30n20b8 4T 1.36・2.15、swath1 4T 1.57 の回はある)。
- markshare_4_0 の 1.15 (粗い確かめ) は種の揺れ: def だけでノード 20.8 万〜35.5 万と振れ、normci (27.0 万〜32.8 万) はその中。
- 案 (保留、利用者の判断): 既定化しない。normci は中立 (害も益も区間の中)。HYNORM の勝ち (glass4・murg・10teams) の多くは擬似費用の項の
  「観測のない間 0」による道筋の変化から来ていて、c・i の部分に一貫した益はない。

## 閉じた (利用者の判断、2026-12-10)

HYNORM は閉じる (`ci` も含め、既定は今のまま)。理由: `ci` は中立 (1T 0.989・4T 1.006) だが、変えた 3 つの項 (打ち切り・推論・衝突) に
一貫した得がなく、lectsched-5-obj で一貫した損。元の HYNORM の勝ちは、擬似費用の項の扱い (観測のない間は 0) による道筋の変化から来ていた。
