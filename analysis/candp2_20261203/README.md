# candp2: 次の既定の候補をまとめて P で測る (準備、2026-12-03)

親 (HEAD5) の依頼 (利用者の承認済み)。段階 2 の計測が終わり次第回す。**まだ計測は始めていない** (BUILD も未定)。
台本は analysis/candp_20261203 の写し (`run.py`・`plan.py`・`summ.py`)。`plan.py` の見積りは candp の既定 (def_t1・def_t4) の実時間。

## 1. 候補の一覧

基準 (def) は計測を始めるときの先端の既定。**時間の越えの直しは既定に入ったので候補ではなく基準に入る**:
DEPEQ (FinV、94fb546d5)、前処理の各段の期限 (GU3W、25144c3ba・7c621dac7、その前の 6dd32ab64、2171e67c3 までの 3 つ)、LCG の伝播の止め (Gm3w)。
rcmix (ROOTCAP_SMOOTH・MIXSLICE) も既定に入った (ea2459437)。SMS=p (Fd1i、a9723c1d3、P で働くのは timtab1 だけ) と WPROD (0897e124d) も既定に入ったので基準に含む。
BUILD は 1a607e6e13・7bc64dbec・ea1154bdb1・c1326d674・2171e67c3・9fd6e0f74・0b359d990・8865fe97d 以降 (cfg.py の注)。ROWDOM の直し (0b359d990、NG9V) は既定の道なので def に含まれる (check_default の qnet1 は 12 → 10 ノード)。

| 設定 | 環境変数 (def に足す) | 担当 | 記録 | cargo test | fuzz | check_default | 備考 |
|---|---|---|---|---|---|---|---|
| objstep | `ENOMOTO_MIP_OBJSTEP_DEC=1`・`ENOMOTO_MIP_OBJINT=hfcldr` | H7if | deep_triptim1_20261203 5・5.4・8 節 | 済 (455、OBJSTEP_DEC つきで落ちた単体テストは ea1154bdb1 で直した) | この値で 7 本 誤答 0 (H7if)、OBJSTEP_DEC も 7 本 誤答 0 (fuzz_dec.out) | 済 | 親の決定: d・r (8 節、ほぼ中立) も入れる。p は fuzz が済んでいないので入れない |
| waitprune | `ENOMOTO_MIP_WAITPRUNE=1` | H7if | 同 6 節 | 済 | 4T 7 本 誤答 0 (hfcl と) | 済 | 4T だけ (1T では何もしない)。効き目は未確認 |
| gap1uw | `ENOMOTO_MIP_GAP1=uw` | JJTM | deep_chromatic_20261203 5 節 | 済 (455) | mip_fuzz_vs_highs 300 誤答 0 (`uwW`+SCALE_CAP) | 済 (41be8cff55) | 既定 u に w を足す |
| tree0 | `ENOMOTO_MIP_ALNS_TREE0=1` | JJTM | 同 6.2 節 | 済 | 200 本 誤答 0 | 済 | 1T だけ |
| subfixs | `ENOMOTO_MIP_SUBFIX_SAME=1` | JJTM | 同 7 節 | 済 | 300 本・対称 200 本 誤答 0 | 済 | |
| scap | `ENOMOTO_MIP_G5SEQ_SCALE_CAP=1` | JJTM | 同 3 節 | 済 | (gap1uw と合わせて) 誤答 0 | 済 | 1T だけ。係数 C=0.1 は入れない |
| rhbsub | `ENOMOTO_MIP_RHBUDGET_SUB=1` | GATE | deep_puriri_20261203 4 節 | 済 (455) | 7 本 誤答 0 (LOCKS_IMPL と) | 済 | |
| vbclq | `ENOMOTO_MIP_VBCLQ=eg` | GU3W | hybrid_20261202 36 節 (4ad6d3989) | 済 | vbclq36/ 誤答 0 | 済 | 既定は e。ほかに要る変数なし (親の決定で腕に入れる) |
| lsbo | `ENOMOTO_MIP_LSBOOST=o` | EwwjY | lsboost_20261202 11 節 | 済 (455) | 7 本 誤答 0 (`owax`) | 済 | LSBOOST の既定は空 |
| compf | `ENOMOTO_MIP_COMPSPLIT=1f` | GU3W | hybrid_20261202 40 節 | 済 (455) | fuzz28 の 5 生成器 × 25 問・mip_fuzz_components 40 問 × 1・1f・1fp × 1T・4T 誤答 0 (fuzz40/) | 済 | 既定 1 に f (成分を解く前に成分ごとに FJ2 で全体の暫定解を組む)。p は足さない。cygnet 1T で最初の解 55.5 → 21.4 秒 |
| ~~cutmarg~~ | `ENOMOTO_MIP_CUTMARG=1` か `t` | JJTM | deep_chromatic_20261203 8 節 | | | | **入れない** (親の決定: P の下見で =1・=t とも既定より遅い、1T 10.33 → 11.97・11.26 秒) |
| combo7 | `ENOMOTO_MIP_HYBRID=elrapgtufn`・`ENOMOTO_MIP_NODEROLE=rtc`・`ENOMOTO_MIP_LCGGAP=su`・`ENOMOTO_MIP_LCGPASS=1` | GU3W (LCGPASS は HNG2) | hybrid_20261202 39 節 (10 問で 1T 8 勝 3 敗・4T 4 勝 2 敗)、LCGPASS は treeconf_20261203 5 節 | 部品は済 | LCGPASS は hyb + LCGPASS の 1T・4T で誤答 0。組み合わせ (n・u・f 入り) は GU3W が比べの後に回す | 部品は済 | 親の決定で入れる (Gm3w の HYBRID h は入れない)。**BUILD は 1a607e6e13・c1326d674 以降** |
| combo7hw | combo7 の `ENOMOTO_MIP_HYBRID` を `elrapgtufnhw` に (h・w を足す)、ほかは combo7 と同じ | Gm3w (文字は Gm3w が確認、HYBRID は文字の有無だけを見るので並びは問わない) | lcg_20261202 21〜23 節 (bnatt500 1T 381〜427 → 134〜228 秒、neos-662469 1T 種 1・2・mzzv42z 1T 種 2 で悪化) | h (252f51716) 455・u と w の直し (8865fe97d) 456 通過 (Gm3w)、9bc097c69 以降で 457 | h は HYBRID=etgwfnh LCGGAP=sutm、w は HYBRID=etgwfnhu LCGGAP=sud で誤答 0 (Gm3w)。combo7hw そのもの (LCGPASS=1 込み) は GATE が回す (下の 4 節) | 一致 (Gm3w) | 親の決定で腕を 1 つ足す (2026-12-04)。d は上積みが揺れの内なので入れない。**BUILD は 8865fe97d 以降** |
| all | 上を全部 (combo7 なし) | | | | | | |
| allc7 | all + combo7 | | | | | | all と並べる (親の決定) |

JJTM は chromaticindex の 4 つを別々の腕にすることを勧める (仕組みが独立、切り分けのため)。4 つを組み合わせて初めて
chromaticindex1024 が解けた (C=0.1 込み) ので、余裕があればまとめた腕を足すのもよい、とのこと。

## 2. 構成の案

- 候補ごとに def に 1 つ足した腕 + all (combo7 なし) + allc7 (all + combo7) + combo7hw + 基準 (def)。片方のスレッドの数でしか道筋が変わらない
  候補は、そのスレッドの数だけで回す (tree0・scap は 1T だけ、waitprune は 4T だけ)。CUTMARG は入れない (親の決定)。
- 1T 14 設定 (def・objstep・gap1uw・tree0・subfixs・scap・rhbsub・vbclq・lsbo・compf・all・combo7・combo7hw・allc7)・4T 13 設定 (tree0・scap なし、
  waitprune あり) = 27 設定、P 58 問 × 種 1〜3 = **4698 回、見積り計 29.9 時間** (candp の既定の実時間で見積る。13 台なら各 2.3 時間、
  14 台なら各 2.1 時間、16 台なら各 1.9 時間)。
- 見積りは def の時間を使っている。候補で遅くなる問題 (60 秒で打ち切り) があると少し延びる。

## 3. 手順 (candp と同じ)

1. 計測を始めるときに cfg.py の BUILD を先端のコミットに決め、`CANDP2_SLOW=0:1.25 python analysis/candp2_20261203/plan.py 14` で shards.json を作る (分担 0 は 20〜25% 遅い GGo5 用に軽く、J4XT)。
   結果のファイルは `git add -f`。計測中は fetch・merge・ビルドをしない。台の再起動で機械が変わったら、行の cpu 欄で見分けて分かれた問題だけ取り直す (J4XT、rel240b)。
2. 各台: ほかの計測が動いていないことを確かめ、`git checkout --detach <BUILD を含む先端>`・`pip install -e .`・check_default、
   `python analysis/candp2_20261203/run.py K` (2 時間の上限で止まったら同じコマンドで続きから)。
3. 集計は `python analysis/candp2_20261203/summ.py`。

## 4. 始める前の確かめ (2026-12-04、GATE)

- BUILD = **9cda9cdc8** (計測の条件の 8 つ 1a607e6e13・7bc64dbec・ea1154bdb1・c1326d674・2171e67c3・9fd6e0f74・0b359d990・8865fe97d を含む)。
- check_default: 6 問とも基準と一致 (air03 0・neos8 0・exp-1-500-5-5 1・qnet1 10・mik 4129・markshare 423181 ノード)。
- combo7hw そのもの (`HYBRID=elrapgtufnhw`・`NODEROLE=rtc`・`LCGGAP=su`・`LCGPASS=1`) の fuzz 7 本: 誤答 0
  (logs は analysis/comboharm_20261124/logs_fuzz_candp2_c7hw)。cargo test (HYBRID=elrapgtufnhw) 457 通過。

## 5. 分担と台 (J4XT と決めた)

`CANDP2_SLOW=0:1.25 python plan.py 14` (分担 0 は 20〜25% 遅い GGo5 用に軽く)。見積りは各 2.16〜2.17 時間 (candp では実際は 1.5〜2 倍)。

| K | 台 | 回数 | K | 台 | 回数 |
|---|---|---|---|---|---|
| 0 | GGo5 | 297 | 7 | FMjE | 351 |
| 1 | FVbj | 324 | 8 | Gw2y | 324 |
| 2 | HwBw | 324 | 9 | Ei45 | 324 |
| 3 | FcsJ | 351 | 10 | EugJ | 351 |
| 4 | GZRx | 351 | 11 | GtSC | 351 |
| 5 | GcYE | 351 | 12 | J2Uo | 324 |
| 6 | FKBv | 351 | 13 | HsTC | 324 |

## 6. 結果 (2026-12-04、4698 行、crash 0)

- 14 分担とも分担表と過不足なく一致 (重なりなし)、どの分担も cpu は 1 種類、commit は 411621e91 (分担 8 は b5c462bf5、どちらも src は 9cda9cdc8 と同じ)。
- 集計は `summ.txt` (`summ.py`)、問題ごとは `summ_perprob.txt` (`--perprob`)。食い違い (誤答) は全腕 0。

| 腕 | 1T 比 [95% 区間] | 1T 解けた数 (既定 124) | 4T 比 [95% 区間] | 4T 解けた数 (既定 141) |
|---|---|---|---|---|
| objstep | 1.004 [0.998, 1.011] | 123 | 1.021 [0.993, 1.049] | 141 |
| waitprune | — | — | 0.992 [0.968, 1.017] | 141 |
| gap1uw | 1.005 [0.986, 1.025] | 124 | 1.018 [0.984, 1.053] | 141 |
| tree0 | 1.009 [0.992, 1.027] | 118 | — | — |
| subfixs | 1.002 [0.994, 1.009] | 122 | 1.043 [1.016, 1.070] | 141 |
| scap | 1.001 [0.993, 1.009] | 123 | — | — |
| rhbsub | 1.003 [0.994, 1.011] | 120 | 1.009 [0.983, 1.035] | 141 |
| vbclq | 1.006 [0.999, 1.013] | 123 | 1.017 [0.976, 1.060] | 140 |
| lsbo | 0.998 [0.987, 1.009] | 124 | 1.003 [0.972, 1.035] | 141 |
| compf | 0.999 [0.992, 1.007] | 123 | 1.015 [0.986, 1.045] | 141 |
| all | 1.003 [0.983, 1.024] | 120 | 1.006 [0.978, 1.034] | 141 |
| combo7 | **1.124 [1.067, 1.184]** | 120 | **1.136 [1.088, 1.187]** | 140 |
| combo7hw | **1.098 [1.044, 1.155]** | 113 | **1.153 [1.101, 1.208]** | 139 |
| allc7 | **1.121 [1.066, 1.180]** | 115 | **1.128 [1.079, 1.179]** | 140 |

- **HYBRID 一式 (combo7・combo7hw・allc7) は 1T・4T とも 10〜15% 遅く、区間の下端も 1.04 を越える。** 解けた数も減る (1T で 4〜11)。
  遅れは nw04・binkar10_1・neos17・hypothyroid-k1・qiu・qnet1・markshare_4_0 など広く出る。両方が時間切れの問題の PI は良くなる
  (1T combo7 12.90 → 11.82 など) が、時間の比の損の方が大きい。combo7hw の h・w は bnatt500 型には効くが、P では combo7 を越えない
  (1T 1.098・4T 1.153、1T の解けた数 113)。
- **ほかの腕は既定とほぼ同じ (比 0.99〜1.04、区間は 1 をまたぐ)。** 目安を全部満たしたのは 1T の lsbo、4T の objstep・rhbsub・all。
  1T の解けた数の減りは、既定が 50〜59 秒で解いた回の 60 秒の境目の入れ替わりがほとんど (rhbsub: eil33-2・mzzv42z ×2・timtab1、
  subfixs: eil33-2・timtab1)。tree0 は 10teams・roll3000・timtab1 などで 6 減る。
  4T の subfixs は 1.043 [1.016, 1.070] で遅い。4T の noswot は waitprune・vbclq・lsbo・compf で全種 1.25 倍超の遅れ。

## 7. 既定化 (親の依頼、利用者の承認、2026-12-04)

- 前の確かめ:
  - dcmulti 1T (all で 3 種とも 1.3 倍、ノード比 1.0): `loo.py` で all から 1 部品ずつ外す回 (種 1〜3 × 3 回、`loo_dcmulti.jsonl`)。中央値は既定 1.37 秒・all 1.30 秒・
    外した各形 1.31〜1.40 秒で、ノードはどれも同じ (3・5)。**手元では遅れが出ない**。P の 1.3 倍 (1.1〜1.7 秒 → 1.5〜2.3 秒) は、1〜2 秒の問題での 0.4 秒の揺れと見る。
  - subfixs 4T (1.043 [1.016, 1.070]): 害の元の 5 問で既定と subfixs を種 1〜6 × 2 回 (`loo_sfx4_*.jsonl`)。比は blend2 0.959・mc11 0.949・noswot 1.092・nw04 0.996・
    rout 0.941、全体 0.986。nw04 は種ごとに 0.42〜2.25 (ノード 0 と 1 の入れ替わり)、noswot は種 2・4 で 1.35〜1.44 (ノード比も同じ向き) だが種 1・5・6 では 0.89〜0.97。
    **揺れと見る**。
  - 本物の害と分かった部品はないので、11 部品を全部既定にした。
- 既定にした形: `OBJSTEP_DEC=1`・`OBJINT=hfcldr`・`WAITPRUNE=1`・`GAP1=uw`・`ALNS_TREE0=1`・`SUBFIX_SAME=1`・`G5SEQ_SCALE_CAP=1`・`RHBUDGET_SUB=1`・
  `VBCLQ=eg`・`LSBOOST=o`・`COMPSPLIT=1f` (どれも `ENOMOTO_MIP_`、`=0`・`off` で前の動き)。
- check_default: mik-250-20-75-4 4129 → 3615・markshare_4_0 423181 → 208456 (目的値同じ、3 回同じ)。GAP1=u だけ戻すと 4381・246191、LSBOOST=0 だけ戻すと
  markshare が 240815 (OBJINT=hfc・OBJSTEP_DEC=0 だけでは変わらない)。11 個を前の値で渡すと前の基準と全部一致。
- HYBRID 一式は既定に入れない: P で 1.10〜1.15 倍、易しい問題での上乗せが元 (6 節)。
- 既定化の後の指摘 (2026-12-04):
  - H7if: 87a7437be で `objstep_dec` を `waitprune_on` の説明文と関数の間に差し込み、説明文が別の関数に付いていた。H7if が直した。
    OBJINT の `d`・`r` は 240 問でほとんど効かない (d で刻みが粗くなったのは 1 問、r で固定の本数が変わったのは 0 問)。害も見えていない。
  - GU3W: compsplit.rs の `f` と VBCLQ の見出しの注釈を直した (b1c65acb9)。
  - EwwjY: `LSBOOST` に値を与えると既定 `o` は置き換わる (`=x` で o が外れ、`=1` にも o は入らない)。ほかの文字を試すときは `ox` のように並べる (lsboost_20261202 12 節)。
