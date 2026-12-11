# rel240b: 段階 2、新しい既定を 240 問で PyPI 0.2.1 と比べる (2026-12-03)

親 (HEAD5) の依頼、利用者の承認済み。段階 1 (analysis/candp_20261203) で P の目安を満たした 4 件を既定に入れた版 (new_def) を、
rel240 (analysis/rel240_20261202) と同じ 240 問・種 1・{1T, 4T}・600 秒で、PyPI 0.2.1 (v021) と比べる。取りまとめ: J4XT。

## 1. 版と設定

- **BUILD = d19f4afa3** (全分担で同じ。run.py が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる)。
  既定に入った 4 件: WPROD (0897e124d)、pre = PREMARG+FACEEFF (75b8a8092)、rcmix = ROOTCAP_SMOOTH+MIXSLICE (ea2459437)、
  cand4 = DEPDROP=s・ROWDOM・GFRST・VB_RELAX (53ebf0671)。OBJPROBE p の学習の直し (6c2b1c473) も入っている。
  この後に push される直し (GU3W の時間の越え、H7if の終わりの遅れなど) は、計測の途中では取り込まない。
- BUILD で cargo test 453 通過、check_default 6 問一致 (J4XT の台)。各台でも計測の前に check_default の全部一致を確かめる。

| 名前 | 中身 | 測る問題 |
|---|---|---|
| `v021_t1`・`v021_t4` | PyPI の enomoto-solver 0.2.1 の既定 (`<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない) | 240 問全部 |
| `def_t1`・`def_t4` | BUILD の既定 (new_def) | 240 問全部 |
| `sms_t1`・`sms_t4` | new_def + `ENOMOTO_MIP_SMS=p` (Fd1i、analysis/deep_murg_20261203) | SMS=p が働く問題だけ (2 節) |

- rseq (`ENOMOTO_MIP_ROOTSEQ=1`) は利用者の判断で外した (根の LP は内点法と単体法の同時実行を続ける)。

## 2. sms を測る問題

sms は全問 × {1T, 4T} を分担表に入れるが、run.py が各台で先に SMS=p の検出だけを短く走らせる (1 スレッド、前処理と対称性の探しの後で止める。
`scan_sms.py` と同じ。問題ごとに 1 回)。位置の行を 1 本も足さない問題では解かずに `"status": "sms_inactive"` の行を残す。
そのような問題では SMS=p は問題を変えず乱数も使わない (Fd1i の確かめ: 違いは検出の手間の時間だけで、1 スレッドの決定的な道は同じ。
check_default を SMS=pqt で回して 6 問ともノード数一致。P の 58 問で働いたのは timtab1 だけ) ので、**集計では new_def と同じ結果として扱い**、
sms/def の比には数えない (summ.py が sms_inactive の行を読まない)。働いた問題の行には検出の結果 (`result.sms`) を残す。
(240 問をまとめて先に走査する案は、問題のファイルの取得に時間がかかるので止めた。scan_sms.py は記録として残す)

## 3. 分担と手順

`plan.py 12` → `shards.json` (1440 行、見積り各 9.0 時間、分担 0 は遅い台用に 7.2 時間): 同じ問題の回 (設定 × 1T・4T) は同じ分担で続けて回す (同じ (問題, 種) の構成を同じ機械で測る)。

各台 (分担 K) の手順:
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木 (worktree) を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_rel240b FETCH_HEAD     # (すでにあれば: cd して git checkout --detach FETCH_HEAD)
cd /home/user/es_rel240b
git checkout d19f4afa3 -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat d19f4afa3 -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache     # 問題のファイルを使い回す (なければ自動で取りに行く。fetch は最後の ENDATA を確かめる)
# 3. ビルドと確かめ
pip install -e .                                               # (か maturin develop --release)
python -c "import highspy" || pip install highspy==1.15.1
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」(mik-250-20-75-4 4129・markshare_4_0 423181)
# 4. PyPI 0.2.1 を別の venv に入れる (rel240 と同じ。PyPI から enomoto-solver を取らない)
git fetch origin wheels-v021
git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
sha256sum /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f
sh scripts/setup_pypi.sh 0.2.1 /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl   # → .v021env
# 5. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/rel240b_20261203/run.py K         # → analysis/rel240b_20261203/res_sK.jsonl (作業木の中)
python analysis/rel240b_20261203/prog.py                       # 進み
```
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み (区切りごと、こまめに): 本体のチェックアウトに写して `git add -f` で commit し、fetch + merge の後 push する
  (rebase・force-push はしない)。本体の merge の後は、本体で pip install -e . を流す (計測は作業木の方の入れたものを使っているので、
  計測中なら本体での入れ直しはしない。入れ直すと計測中の import 先が変わる)。

## 3.1 DEPEQ の秒 (計測の後に各台で)

HEAD5 の連絡 (2026-12-03 11:21): d19f4afa3 の既定 (DEPDROP=s) の従属な等式を探す段 (DEPEQ) は、期限を見ずに長く回ることがある
(square47 4T・60 秒でこの段だけ約 300 秒。直しは FinV)。計測は止めずに続ける。計測の行にはログがないので、各台で計測が終わった後に、
同じ作業木・同じ版で `python analysis/rel240b_20261203/depeq_scan.py K` を回し (分担 K の問題ごとに前処理と対称性の探しの後で止める走らせを
1 スレッドで 1 回、`MIP: DEPEQ` の秒を拾う)、`depeq_sK.jsonl` を res と一緒に commit・push する。
summ.py は DEPEQ が 30 秒 (DEPEQ_FLAG) 以上の問題に印を付けて一覧にし、その問題を除いた集合の比も出す。

## 4. 集計

`python analysis/rel240b_20261203/summ.py`: rel240 の summ.py と同じ形。対は def/v021 と sms/def (sms を測らなかった問題は数えない。
new_def と同じとして扱う)。比 (ずらし 10 秒、600 秒)、解けた数、食い違い (誤答)、時間切れの問題の主ギャップと PI、600 秒の越え。

(結果は終わってから)

## 5. 結果 (12 分担がそろった、2026-12-03 19:50 UTC)

行 970 (v021・def は 240 問 × 1T・4T の全部、sms は SMS=p が働いた 5 問 × 1T・4T。働かなかった 235 問の sms は sms_inactive で new_def と同じとして数えない)。
取り直し 1 行 (ns1952667 def_t1、分担 10 の台の再起動で機械が分かれたため)。集計は `summ.txt` (summ.py、ずらし 10 秒・600 秒)。

- **誤答 0**。
- crash・killed 7: neos-3402454-bohle の 4 回 (def・v021 の両方、16 GB の台のメモリ不足 -9、rel240 と同じ)、neos-5114902-kasavu の v021 2 回 (上限 + 300 秒の打ち切り、rel240 と同じ)、
  rail02 v021_t4 (-9 が 2 回)。new_def だけが落ちた回はない。
- DEPEQ (3.1 節): 240 問全部を測った。30 秒以上は square47 (275 秒) と square41 (96 秒) の 2 問だけ (ほかは 0.6 秒以下)。
  2 問を除いても比は変わらない (下の表の 3 行目)。square47 4T の new_def は DEPEQ の分で解なしの時間切れ (v021 は 16)。
- 成分分解の疑い (最初の解が全体の履歴 MIP-INC にない回) 27 回は PI から外した。

### new_def / v021 (1 より小さければ new_def が速い)

| スレッド | 集合 | 比 [95% 区間] | 解けた数 v021 → new_def | v021 だけ / new_def だけ | 1.25 倍超の遅れ / 0.8 倍未満 | 時間切れの問題の主ギャップ v021 → new_def (new_def 勝ち / 負け) |
|---|---|---|---|---|---|---|
| 1T | 240 問 | 0.983 [0.938, 1.031] | 83 → 96 | 3 / 16 | 14 / 23 | 0.3335 → 0.3133 (55 / 27) |
| 1T | M 186 問 | 1.007 [0.962, 1.054] | 76 → 85 | 2 / 11 | 13 / 16 | 0.2394 → 0.2348 (44 / 17) |
| 1T | 240 問 − DEPEQ 2 問 | 0.983 [0.937, 1.031] | 83 → 96 | 3 / 16 | 14 / 23 | 0.3276 → 0.3071 |
| 4T | 240 問 | 1.012 [0.961, 1.066] | 110 → 112 | 6 / 8 | 23 / 25 | 0.2783 → 0.2597 (43 / 36) |
| 4T | M 186 問 | 1.033 [0.971, 1.100] | 99 → 101 | 5 / 7 | 20 / 19 | 0.1692 → 0.1767 (25 / 29) |
| 4T | 240 問 − DEPEQ 2 問 | 1.012 [0.961, 1.066] | 110 → 112 | 6 / 8 | 23 / 25 | 0.2791 → 0.2515 |

- v021 だけ解けた: 1T neos-3627168-kasai・neos-631710・rail507、4T CMS750_4・app1-2・neos-3627168-kasai・neos-4413714-turia・rocII-5-11 ほか。
- 大きく遅れた問題: 1T neos-911970 6.2 倍・kasai 5.5 倍・neos-631710 5.0 倍、4T kasai 10.9 倍・cbs-cta 8.4 倍 (1.6 → 87.8 秒)・CMS750_4 7.7 倍。
- new_def が解なしで v021 に解がある組: neos-3216931-puriri 1T・4T、s100 1T、app1-2 4T、square47 4T (DEPEQ)。
- 600 秒の越え: new_def の最大は savsched1 4T の +14.0 秒 (前処理 147 秒の問題)、ほかは +2.2 秒以下。v021 は最大 +44.6 秒。

### sms / new_def (SMS=p が働いた 5 問: lectsched-5-obj・ic97_potential・neos-3046615-murg・neos-5107597-kakapo・timtab1)

| スレッド | 比 [95% 区間] | 解けた数 new_def → sms | 目立つ差 |
|---|---|---|---|
| 1T | 0.692 [0.277, 1.728] | 1 → 2 | murg を解く (56.8 秒、new_def は時間切れ)。timtab1 は 1.45 倍遅い (46.8 → 72.4 秒) |
| 4T | 0.810 [0.618, 1.062] | 1 → 2 | murg を解く (297.7 秒)。1.25 倍超の遅れなし |
