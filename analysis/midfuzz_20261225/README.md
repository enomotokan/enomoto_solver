# midfuzz_20261225: 中規模ランダム MIP による誤答検出 (JJTM)

- gen.py: 問題生成 (`python3 gen.py dir type seed_start count`)。型は bp, bp2, gapi, gapu, col, pcmax, rcmax, cfl, mkp, fcnf, seq。
  問題は /home/user/mf_mps (リポジトリ外)。bp59.mps は analysis/packalns_20261225 から。
- run.py: `python3 run.py out.jsonl true.jsonl th seed tl MPS...`。HiGHS (gap 0) を真値として true_JJTM.jsonl に保存し、
  当ソルバーを子プロセスで解いて worse / infeas / bound / solviol を判定する。MF_LOG=1 で restart・ORBHIDE・MERGEMAP・orbitope・ORBROWS_CHECK BAD の行数を数える。

## 結果 (4T, seed 0, 各 60 秒)

- r4_JJTM.jsonl: 旧版 a242912a27。元 10 型 300 問は誤り 0。bp2 100 問で 2 件 (bp2_44 18 vs 17, bp2_84 22 vs 21)。
  seed 0–5 の誤り率は bp59 2/6、bp2_44 1/6、bp2_84 4/6。
- fx4_JJTM.jsonl: 修正版 dfd5104129 (ORBHIDE・MERGEMAP 入り)。上の 3 問 × seed 0–5 は 0/18、全 401 問 (seed 0) も誤り 0。

| 型 | 問数 | 時間切れ 旧 | 時間切れ 修正 | 合計秒 旧 | 合計秒 修正 |
|---|---|---|---|---|---|
| bp | 30 | 1 | 2 | 146 | 271 |
| bp2 | 100 | 9 | 10 | 993 | 1348 |
| cfl | 30 | 2 | 1 | 421 | 376 |
| col | 30 | 0 | 0 | 28 | 23 |
| fcnf | 30 | 1 | 1 | 52 | 58 |
| gapi | 30 | 0 | 0 | 1 | 1 |
| gapu | 30 | 7 | 7 | 13 | 13 |
| mkp | 30 | 0 | 0 | 64 | 64 |
| pcmax | 30 | 0 | 0 | 955 | 1003 |
| rcmax | 30 | 5 | 6 | 538 | 565 |
| seq | 30 | 0 | 0 | 62 | 82 |

- 修正版は bp・bp2 で遅い (合計 1139→1619 秒)。目立つのは bp2_51: 旧版は根 0.1 秒で 12 (最適)、修正版は 13 のまま時間切れ
  (下界 12, 134417 ノード, ORBHIDE 2 回)。ほかに旧版最適→修正版時間切れは bp_2, bp2_13, bp2_58。
- ORBHIDE は bp 5/30、bp2 41/100 で出た。MERGEMAP は 0。

## 1T (修正版 dfd5104129, seed 0, 60 秒, fx1_JJTM.jsonl)

元 10 型の各 seed 1–8 (80 問) と bp2_1..20 (20 問)。誤り 0。

| 型 | 問数 | 時間切れ 4T | 時間切れ 1T | 合計秒 4T | 合計秒 1T | ORBHIDE (1T) |
|---|---|---|---|---|---|---|
| bp | 8 | 1 | 3 | 121 | 183 | 3 |
| bp2 | 20 | 1 | 5 | 215 | 450 | 8 |
| cfl | 8 | 0 | 0 | 86 | 179 | 0 |
| col | 8 | 0 | 0 | 10 | 26 | 0 |
| fcnf | 8 | 0 | 0 | 16 | 24 | 0 |
| gapi | 8 | 0 | 0 | 0 | 0 | 0 |
| gapu | 8 | 1 | 1 | 2 | 4 | 0 |
| mkp | 8 | 0 | 0 | 19 | 49 | 0 |
| pcmax | 8 | 0 | 0 | 136 | 185 | 0 |
| rcmax | 8 | 0 | 0 | 12 | 25 | 0 |
| seq | 8 | 0 | 0 | 45 | 97 | 0 |

## ORBROWS 入り c730b72749 (or_JJTM.jsonl, MF_ENV="ENOMOTO_MIP_ORBROWS_CHECK=1")

bp59・bp2_44・bp2_84 × seed 0–5 × 4T/1T の 36 回。誤り 0、`MIP_ORBROWS_CHECK: BAD` 0 行、最後の集計行はどれも `0 bad`
(bp2_44 は 4T seed 1–5 と 1T 全部が根で解け、集計行が出ない)。集計行の checked は 2 の冪で出るので、最後に出た行の値。

- 4T は全部最適 (bp2_84 seed 2 も 4.7 秒、dfd5104129 では時間切れ)。
- 1T は bp59 が seed 1, 2, 3, 5 で時間切れ (18, 下界 17)。bp2_84 は全部最適だが 7–55 秒。
- 前回の測定は run.py が子の環境から ENOMOTO_ 変数を全部外していたので検査が効いておらず、捨てた。MF_ENV で渡すように直した。

## 切り分け (c730b72749, 4T, seed 0–4, ORBROWS_CHECK 付き)

| 版 | 誤り | BAD 行が出た回 | 備考 |
|---|---|---|---|
| ENOMOTO_MIP_ORBROWS=0 (ORBHIDE は有効), ab_ORBROWS0_JJTM.jsonl | 0/15 | 12/12 (bp2_44 s1–4 は根で解ける) | 集計 195〜9834 bad、答えは全部正しい |
| ENOMOTO_MIP_ORBHIDE=0 (ORBROWS は有効), ab_ORBHIDE0_JJTM.jsonl | **3/15** | 0 | bp2_84 s3・s4 が 22 (真 21)、bp59 s4 が 18 (真 17)。どれも bound も真値超え |

- PACKALNS によると ORBHIDE は 1 つ目の誤り (再スタートの前処理で消えた列の仮の 0 を本当の値と読む) の直しそのもので、=0 の誤答はその誤りの再現。
  ORBROWS は別の誤り (親と子の行の順の食い違い) の直しで、=0 で BAD が多く誤答はまれなのは fuzz で見た姿と同じ。未知の原因が残っているわけではない。

## 短い検査一式 kit.sh (4 分ほど)

`bash kit.sh 版の python 置き場 [出力置き場]`。問題は gen.py で作り直す (bp2_44・bp2_84・bp2_51、bp59 は packalns_20261225 から)。
すべて 4T・60 秒・ORBROWS_CHECK 付き。

- A: 既定の設定。旧版 a242912a27 で誤った 7 回 (bp59 s1,s2 / bp2_44 s0 / bp2_84 s0,s1,s3,s4)。
- B1–B3: ENOMOTO_MIP_ORBHIDE=0 (1 つ目の誤りの直しを外す) で bp2_84 s3,s4 と bp59 s4 を 3 回。直しを別の形に作り替えるときの確かめ用で、外した版では誤るのが正しい。
- C: bp2_51 s0 の速さ (dfd5104129 では 13 のまま時間切れ、旧版と c730b72749 は根で 0.1 秒)。

c730b72749 で 2 回回した結果: A 0/7 (2 回とも)、B は 1 回目 1/3、2 回目 B1・B2・B3 とも 1/3
(bp59 s4 が 18 で 2 回、bp2_84 s3 が 22 で 1 回)、C は 0.1 秒で 12。所要 3 分 46 秒。
4T は同じ種でも揺れるので B は 3 回回す。既定の版 (A・C) で誤りや BAD が出たときだけ新しい原因と読む。
