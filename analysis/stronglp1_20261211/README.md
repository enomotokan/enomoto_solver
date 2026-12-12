# 強い LP の木の作業者 1 本 (STRONGLP1、2026-12-11、既定は切)

HEAD5 の依頼 (利用者の承認)。印は `ENOMOTO_MIP_STRONGLP1`。2 スレッド以上の木だけの機能で、1T は何も変わらない。

背景: analysis/cpsatab_20261202/README.md の 2〜3 節。
- CP-SAT の 4 ワーカーで一番効いていたのは、強い LP (linearization_level 2、カットを含む) の木を別の作業者として持つこと (`max_lp`) だった。
  - neos-662469: ギャップ 0.47 → 0.0003。
  - supportcase6: 0.31 → 0.001。
- 全員を強い LP にする形 (`lin2`) では、この跳びは出ない。効いているのは作業者の「違い」。
- 当方の 4T の木のスレッドは、全部同じ設定。

## 0. 過去に試した形との違い

| 試し | 中身 | 結果 | この試作との違い |
|---|---|---|---|
| NODEROLE `r`・`c`・`t` (cpsatab 6 節〜) | LP の潜り 1 本 (根で 1 本、根のカットの合間、木で役として) | 4T の supportcase6・neos-662469 が大きく良くなる。P・240 の候補 | 潜りは 1 本道で、強い LP (分離) は持たない。全スレッドが同じ規則で役を選ぶ |
| cpsatab 5 節 (全スレッドに毎ノード分離、`NODE_CUT_FREQ=1`) | 全スレッドの分離を強める (`lin2` に当たる) | 60 秒では木に入らず、効きようがなかった | こちらは 1 本だけを違う性格にする |
| TREE_RACING・Portfolio (既定は切) | 根の後の競争、またはスレッドごとに違う設定で別々に解く | 既定にならなかった | こちらは共有の木・共有の解・共有の溜め場のまま、1 本のノード処理だけを変える |
| TREEDEPTH (11-21) | 木の中の分離を深さ別に見た | 深さで予算を変える根拠はない。効き目はギャップが説明する | 深さは使わない。1 本に全ノードで根と同じ分離をさせる |
| LOCALCUT (12-04) | ノードの局所の境界で分離 | 9 問・60 秒で揺れの範囲 | こちらは大域のカット (溜め場に入り、全スレッドに共有) |

## 1. 中身 (src/mip/solver.rs、`stronglp1_on`・`stronglp1_has`・`Solver::slp1`)

- **どの 1 本か:** 番号がヒューリスティクス役のすぐ下の木のスレッド (`pool_tid + 1 + heur_k == threads`)。4T なら tid 2、2T なら tid 1。ヒューリスティクス役 (tid 3) とは重ならない。
- **`s` (強い分離):** その 1 本は、潜りの子も含む全てのノードで次の 2 つをする。
  - 溜め場のカットを本数の制限なしに戻す。既定は、待ち行列から取ったノードで 10 本まで。
  - 木の分離 (`ENOMOTO_MIP_TREE_SEP` のラウンド) を、時間の予算なしに、根と同じラウンド数 (`ENOMOTO_T_MIP_CUT_ROUNDS`、25) まで回す。LP の値が伸びる間だけ続け、伸びの規則は既定と同じ 1.01 倍。
- **`d` (葉まで潜る):** その 1 本は、潜りの打ち切り (SCIP の maxplungequot、`nb_plunge_quot`) を外して葉まで潜る。CP-SAT の作業者のように、深さ優先で潜り切る。
- **`a` (成果と手間で役を戻す):** その 1 本は、待ち行列から取るたび (潜りの始め) に、役 {既定, 強い (`s`・`d`)} を Thompson 抽出で選ぶ。
  - 当たり: 前の選びから、このスレッドが暫定解を良くしたか、全体の下界が上がったか。
  - 比べ方: 抽出した率を、その役の潜り 1 本の平均の秒で割る (成果 / 手間)。
  - まだ引いていない役は先に引く (強い役から)。本数の割合や新しい閾値は置かない。
- 見つけた解・衝突・境界・カットは、今の共有の道 (共有の暫定解・溜め場・待ち行列) で渡す。
- 数え: その 1 本の終わりに次の行を出す。
  - `MIP: STRONGLP1 tid … nodes … sep rounds … (in plunges …) cuts added … sep secs … pool rounds … pool cuts … incumbents … gain sum …`
  - `a` の役の (当たり/回数, 秒)。
  - 暫定解を良くしたときは、その時刻とノード。

## 2. 下見 (5 問 × 4T・種 1・120 秒、腕 def・s・d・sd・sda、scratchpad で回した)

| 問題 | def | s | d | sd | sda |
|---|---:|---:|---:|---:|---:|
| neos-662469 | 184393.5 | 184390.5 | 184388.0 | 184384.5 | 184384.5 |
| mzzv11 (最適の秒) | 44.7 | 39.7 | 43.3 | 42.5 | 46.1 |
| 30n20b8 (最適の秒) | 26.7 | 35.4 | 25.5 | 29.6 | 25.9 |
| nursesched-medium-hint03 | 1083 | 1048 | 1048 | 1083 | 1083 |
| splice1k1 | −181 | −181 | −181 | −181 | −181 |

- どの差も 4T の揺れの中。
- neos-662469 で、強い 1 本が自分で暫定解を良くしたのは `d` で 1 回、`sda` で 2 回 (81.6 秒・88.5 秒)。`s`・`sd` は 0 回。
- 分離の伸びは小さい。neos-662469 は根の下界が最適値にほぼ届いている (184366 対 184384)。
- nursesched・splice1k1 は、120 秒では木のノードがほとんどない (1〜6)。
- supportcase6 は 60 秒では木に入らない。600 秒の本計測で見る。
- 本計測の腕は `sda` にした。`a` は役を戻す形で、強い役が外れる問題での害を抑えるため。

## 3. 確かめ

- cargo test 514 通過 (版 1773983b6)。
- check_default: 全部一致 (`check_default.out`)。既定は切なので、既定の道筋は変わらない。
- fuzz (本当の 4T、highspy 1.16.1、`ENOMOTO_MIP_STRONGLP1=sda`、`fuzz_sda_t4.out`): 16 本とも誤答 0。
  - 対象は fuzzthreads の一式 15 本と fuzz_domcol 2000 問。
  - fuzz_tiny・fuzz_tiny2 の refbad 1 は、比べ先の HiGHS 1.16.1 の誤り。
  - 1T は印があっても何も変わらないので回さない。

## 4. 本計測 (plan.py → shards.json、run.py)

- 11 問 (cpsatab) と解探しの組 primalset の 56 問 (HEAD5 の追加の依頼) の和 (61 問) を、4T・種 1〜3・600 秒で回す。
- P58 も 4T・種 1〜3・60 秒で回す。
- 腕は def と slp (`sda`)、合わせて 714 回、見積り約 63 時間。
- 結果の行には `result.trace` (`ENOMOTO_MIP_TRACE_INC` の改善の履歴) と、`MIP: STRONGLP1` の行 (`slp_lines`) を残す。
- 集計は analysis/primalset_20261211/summ.py。最初の解の時刻・primal integral・最終の主ギャップを出す。P58 は時間の比と解けた数で見る。

### 4.1 回し方 (手伝いの台)

ほかの計測・ビルドとは重ねない。始める前に `ps` で、ほかの計測が動いていないことを確かめる。ENOMOTO_ の環境変数は外から足さない (run.py が全部外す)。

1. 作業木を用意する。本の作業場を使う場合は、fetch・merge したうえで src などを build に合わせる。
   ```
   git fetch origin ccr-1beed81b-ex0uhq && git merge origin/ccr-1beed81b-ex0uhq
   git checkout 1773983b66d6 -- src python Cargo.toml Cargo.lock pyproject.toml
   git diff --stat 1773983b66d6 -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
   ```
2. highspy を 1.16.1 にする (`pip install highspy==1.16.1`)。
3. ビルドして入れる (`pip install -e .`)。続けて `python analysis/protoscreen_20261124/check_default.py` が「全部一致」になることを確かめる。
4. リポジトリの根で、run_in_background・timeout 7200000 で回す。
   ```
   timeout 6900 python analysis/stronglp1_20261211/run.py <分担の番号>
   ```
   - 始めに、入っている enomoto_solver の src などが build と同じかを確かめ、違えば止まる。
   - 6900 秒で止まったら、同じ版・同じコマンドで続きから回る。分担は約 16 時間なので、8〜9 回かかる。
   - OPENBLAS_NUM_THREADS=1 は run.py が立てる。
5. 終わったら `analysis/stronglp1_20261211/res_s<番号>.jsonl` を `git add -f` してコミットし、`bash scripts/push_checked.sh ccr-1beed81b-ex0uhq` で push する。
   - push_checked.sh は計測の間は呼ばない (ビルドが走る)。
   - 長い分担なので、区切りで途中の結果を push してもよい。ただしそれは、次の区切りを始める前に限る。
   - logs/ はコミットしない。
   - 終わったら Gw2y (session_01HrNYnGw2ye2ijZRBDbh9MQ) に一言 (行数・crash の数・コミット)。crash や答えの食い違いがあれば、その時点で知らせる。

分担: 0 Gw2y、1 Ei45 (別件の区切りの後)、2 GrY、3 FVZW。

#### 4.1.1 分担 3 の振り替え (2026-12-12)

FVZW のセッションが切断・待機のままで分担 3 に着手していなかったため、分担 3 の 34 項目を
分担 4 (Gw2y、先頭 8 項目: splice1k1〜markshare2) と分担 5 (GrY、残り 26 項目: neos-848589〜gt2 と P58 の 19 問) に分けた。
`shards.json` の `shards[3]` はそのまま残し、集計は res_s0・s1・s2・s4・s5 を使う (s3 が後から出ても重複は集計で落とす)。
分担 1 を終えた Ei45 に、分担 4 の後半 4 項目 (ns1644855・markshare2 など) を分担 6 として振り替えた。分担 4 は先頭 4 項目になる。集計は res_s0・s1・s2・s4・s5・s6。
