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
