# candp2: 次の既定の候補をまとめて P で測る (準備、2026-12-03)

親 (HEAD5) の依頼 (利用者の承認済み)。段階 2 の計測が終わり次第回す。**まだ計測は始めていない** (BUILD も未定)。
台本は analysis/candp_20261203 の写し (`run.py`・`plan.py`・`summ.py`)。`plan.py` の見積りは candp の既定 (def_t1・def_t4) の実時間。

## 1. 候補の一覧

基準 (def) は計測を始めるときの先端の既定。**時間の越えの直しは既定に入ったので候補ではなく基準に入る**:
DEPEQ (FinV、94fb546d5)、前処理の各段の期限 (GU3W、25144c3ba・7c621dac7、その前の 6dd32ab64)、LCG の伝播の止め (Gm3w)。
rcmix (ROOTCAP_SMOOTH・MIXSLICE) も既定に入った (ea2459437)。

| 設定 | 環境変数 (def に足す) | 担当 | 記録 | cargo test | fuzz | check_default | 備考 |
|---|---|---|---|---|---|---|---|
| objstep | `ENOMOTO_MIP_OBJSTEP_DEC=1`・`ENOMOTO_MIP_OBJINT=hfcl` | H7if | deep_triptim1_20261203 5・5.4 節 | 済 (455) | hfcl は 7 本 1T・4T 誤答 0。**OBJSTEP_DEC は未 (計測の前に H7if が回す)** | 済 | まとめてよい (H7if)。OBJINT は hfcl だけ (p・d・r は入れない) |
| waitprune | `ENOMOTO_MIP_WAITPRUNE=1` | H7if | 同 6 節 | 済 | 4T 7 本 誤答 0 (hfcl と) | 済 | 4T だけ (1T では何もしない)。効き目は未確認 |
| gap1uw | `ENOMOTO_MIP_GAP1=uw` | JJTM | deep_chromatic_20261203 5 節 | 済 (455) | mip_fuzz_vs_highs 300 誤答 0 (`uwW`+SCALE_CAP) | 済 (41be8cff55) | 既定 u に w を足す |
| tree0 | `ENOMOTO_MIP_ALNS_TREE0=1` | JJTM | 同 6.2 節 | 済 | 200 本 誤答 0 | 済 | 1T だけ |
| subfixs | `ENOMOTO_MIP_SUBFIX_SAME=1` | JJTM | 同 7 節 | 済 | 300 本・対称 200 本 誤答 0 | 済 | |
| scap | `ENOMOTO_MIP_G5SEQ_SCALE_CAP=1` | JJTM | 同 3 節 | 済 | (gap1uw と合わせて) 誤答 0 | 済 | 1T だけ。係数 C=0.1 は入れない |
| rhbsub | `ENOMOTO_MIP_RHBUDGET_SUB=1` | GATE | deep_puriri_20261203 4 節 | 済 (455) | 7 本 誤答 0 (LOCKS_IMPL と) | 済 | |
| vbclq | `ENOMOTO_MIP_VBCLQ=eg` | GU3W | hybrid_20261202 36 節 (4ad6d3989) | 済 | vbclq36/ 誤答 0 | 済 | 既定は e。ほかに要る変数なし。入れるかは combo7 の結果と合わせて親が決める |
| lsbo | `ENOMOTO_MIP_LSBOOST=o` | EwwjY | lsboost_20261202 11 節 | 済 (455) | 7 本 誤答 0 (`owax`) | 済 | LSBOOST の既定は空 |
| ~~cutmarg~~ | `ENOMOTO_MIP_CUTMARG=1` か `t` | JJTM | deep_chromatic_20261203 8 節 | | | | **入れない** (親の決定: P の下見で =1・=t とも既定より遅い、1T 10.33 → 11.97・11.26 秒) |
| combo7 | `ENOMOTO_MIP_HYBRID=elrapgtufn`・`ENOMOTO_MIP_NODEROLE=rtc`・`ENOMOTO_MIP_LCGGAP=su` (または n を抜いた combo7x: `HYBRID=elrapgtuf`) | GU3W | hybrid_20261202 39 節 (未) | 部品は済 | 組み合わせ (n・u・f 入り) は未 (比べの後) | 部品は済 | 比べの途中 (10 問 × 1T/4T × 種 1〜3、19:30 UTC ごろの見込み)。combo7 か combo7x かを結果で決める |
| all | 上を全部 (確定したもの) | | | | | | |

JJTM は chromaticindex の 4 つを別々の腕にすることを勧める (仕組みが独立、切り分けのため)。4 つを組み合わせて初めて
chromaticindex1024 が解けた (C=0.1 込み) ので、余裕があればまとめた腕を足すのもよい、とのこと。

## 2. 構成の案

- 候補ごとに def に 1 つ足した形 + 全部入り (all) + 基準 (def)。片方のスレッドの数でしか道筋が変わらない候補は、そのスレッドの数だけで回す
  (tree0・scap は 1T だけ、waitprune は 4T だけ)。
- 今確定している 9 候補: 1T 10 設定・4T 9 設定 = 19 設定、P 58 問 × 種 1〜3 = **3306 回、見積り計 21.1 時間**
  (candp の既定の実時間で見積る。13 台なら各 1.6 時間、10 台なら各 2.1 時間)。
- CUTMARG は入れない (親の決定)。combo7 (または combo7x) を足すと 21 設定・3654 回・約 23 時間 (13 台で各 1.8 時間)。chromaticindex の 4 つをまとめた腕も足すなら 1T・4T で
  +2 設定 (約 +2.2 時間)。
- 見積りは def の時間を使っている。候補で遅くなる問題 (60 秒で打ち切り) があると少し延びる。

## 3. 手順 (candp と同じ)

1. 計測を始めるときに cfg.py の BUILD を先端のコミットに決め、`python analysis/candp2_20261203/plan.py <台の数>` で shards.json を作る。
2. 各台: ほかの計測が動いていないことを確かめ、`git checkout --detach <BUILD を含む先端>`・`pip install -e .`・check_default、
   `python analysis/candp2_20261203/run.py K` (2 時間の上限で止まったら同じコマンドで続きから)。
3. 集計は `python analysis/candp2_20261203/summ.py`。
