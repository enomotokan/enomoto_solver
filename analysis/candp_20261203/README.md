# candp: 既定の候補をまとめて P で測る (段階 1、2026-12-03)

目的: 2026-12-02 にたまった既定の候補のうち、P で害のないものを選ぶ (選んだものは既定に入れ、段階 2 で 240 問を PyPI 0.2.1 と比べる。別に組む)。
親 (HEAD5) の依頼、利用者の承認済み。

## 1. 設定

版: BUILD = a6a422890 (ブランチ ccr-1beed81b-ex0uhq の組んだときの先端。CONTLP・FJ の符号の直し・連鎖の手の速い形・DLSTRICT の直し・
square47 の前処理の期限の直しなどが既定に入った版)。この版で cargo test 445 通過、check_default 6 問一致 (`check_default.out`)。

P = MIPLIB の 58 問 (analysis/cbcimpl_20261029/probs.py) × 種 1〜3 × {1T, 4T} × 12 設定、60 秒、4176 回。

| 名前 | 環境変数 (def に足す) | 出どころ・確かめ |
|---|---|---|
| def | (なし) | BUILD の既定 |
| wprod | `ENOMOTO_MIP_WPROD=1` | survey_20261202 3.3・4.4 節。`r` 以外の値は min^0.4·max^0.6 の並び (src/mip/pseudocost.rs `gain_prod`)。`=0` でも入るので注意 |
| rtc | `ENOMOTO_MIP_NODEROLE=rtc` | cpsatab_20261202 6 節 |
| hyb | `ENOMOTO_MIP_HYBRID=elrapgt`・`ENOMOTO_MIP_NODEROLE=rtc`・`ENOMOTO_MIP_LCGGAP=s` | hybrid_20261202 22・25 節 (GU3W に確かめた)。Gm3w の `LCGX=e` は入れない (Gm3w: 12 問 × 種 1 の根拠だけ、比べの途中) |
| lcg1 | `ENOMOTO_MIP_LCG1=oir` | lcg_20261202 1・3 節 (Gm3w に確かめた。ほかに要る変数なし。`1` は `oirkwbl` で多すぎる) |
| pre | `ENOMOTO_MIP_PREMARG=rdg`・`ENOMOTO_MIP_FACEEFF=1` | longpre_20261202 2・3.1・4.1 節 |
| rcmix | `ENOMOTO_MIP_ROOTCAP_SMOOTH=1`・`ENOMOTO_MIP_MIXSLICE=1` | hybrid_20261202 12・13 節 (GU3W)。SMOOTH は既定の `ROOTCAP=k` に頼る。5 と 6 は別の設定 |
| dng | `ENOMOTO_MIP_DIVENOGOOD=1` | divenogood_20261202 |
| lsb | `ENOMOTO_MIP_LSBOOST=dgknv` | lsboost_20261202 6 節 (d・g・kn と v を 1 本に。`1` は `rbdqfgv` で k・n を含まないので使わない) |
| dom | `ENOMOTO_MIP_DOMCOL_ALL=rn`・`ENOMOTO_MIP_PROBE_EQUIV_ALL=1` | cpsatpre_20261202 7.3 節 (4T の nu25-pr12・nu120-pr12 の遅れを P で確かめる前提) |
| cand4 | `ENOMOTO_MIP_DEPDROP=s`・`ENOMOTO_MIP_ROWDOM=1`・`ENOMOTO_MIP_GFRST=1`・`ENOMOTO_MIP_VB_RELAX=1` | rel240_20261202 の cand (FinV が切り分け中。まとめて 1 設定でよいと確かめた) |
| all | 上を全部 (17 個) | 値の食い違いはない (NODEROLE は rtc と hyb で同じ)。HYBRID・MIXSLICE が混ざる |

どれも、この版では未設定なら使われない (今の既定に入ったものはない。読む所は各 README と src)。

## 2. 分担と手順

`plan.py 13` → `shards.json`: 同じ (問題, 種) の 24 回 (12 設定 × 1T・4T) は同じ分担で続けて回す。見積り (heurcont_20261202/s2/p の既定の実時間) で各 2.1 時間、計 27.3 時間。

各分担 K の手順 (リポジトリの根で):
1. ほかの計測が動いていないこと (`ps aux | grep run.py`) を確かめる。計測中はビルドしない。
2. `git fetch origin ccr-1beed81b-ex0uhq && git checkout --detach origin/ccr-1beed81b-ex0uhq` (この台本を含む先端。src は BUILD と同じでなければ run.py が止まる)。
3. `pip install -e .` (か `source .venv/bin/activate && maturin develop --release`)。
4. `python analysis/candp_20261203/run.py K` (2 時間の上限で止まったら同じコマンドで続きから。setsid・nohup は使わない)。
   問題のファイルは fetch が最後の行が ENDATA かを確かめ、だめなら取り直す。
5. 終わったら `git checkout ccr-1beed81b-ex0uhq && git fetch origin ccr-1beed81b-ex0uhq && git merge --no-edit FETCH_HEAD` の後、
   `git add -f analysis/candp_20261203/res_sK.jsonl` でコミットして push (rebase・force-push はしない)。

## 3. 集計

`python analysis/candp_20261203/summ.py [--perprob]`: 候補ごとに def との SGM の比 (ずらし 1 秒、95% 区間)、解けた数、全種 1.25 倍超の遅れ (ノード数の比つき)、
食い違い (誤答)、時間の越え、両方が時間切れの回の主ギャップと PI。採用の目安: 区間の上端 ≲ 1.05、解けた数が減らない (揺れで説明できるものは除く)、
全種 1.25 倍超の遅れがない、誤答 0。

(結果は終わってから)
