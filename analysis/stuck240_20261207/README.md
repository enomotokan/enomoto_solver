# stuck240: 一般の問題の詰まり所を今の既定で洗い直す (2026-12-07)

親 (HEAD5) の依頼 (利用者の依頼)。LCG 系の作業とは別に、平均を上げる作業の入口。取りまとめ: J4XT。
1. rel240c と同じ 240 問で、今の既定と HiGHS 1.15.1 を比べ、負けている問題 (1.5 倍以上遅い・HiGHS だけ解ける・時間切れで主ギャップが HiGHS より悪い) を 1T・4T で挙げる。
2. 負けた問題を今の既定のログ (ENOMOTO_MIP_LOG=1) で時間の内訳 (前処理・根の LP・根のカット・根の解探し・木・メモリ) に分け、
   analysis/bighighs_20261201 の型 A〜H に当てはめる (新しい型は足す)。
3. bighighs §4 の試作 (既定は切) の今の状態をまとめる。
4. 「平均への寄与 × 直す手間」で手を入れる順の案を出す。

## 1. 版と設定

- **BUILD = 706f24307** (全分担で同じ。run.py が src・python・Cargo.*・pyproject.toml の差を確かめ、違えば止まる)。
  rel240c (3ebfad861) の後に既定が多く変わった (efi・pieqo・SYMFAST rp・ROOTFJ k・CLOSESTOP・IMPLBD_CLQ・TREE0DROP・MCF_SKIPTRIED・
  GAP1_FFADAPT e など、docs/improvement_history.md の 2026-12-05〜07 の節) ので、当方は rel240c の行を使わず回し直す。
- BUILD で cargo test 471 通過、check_default 6 問一致 (J4XT の台。qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)。

| 名前 | 中身 |
|---|---|
| `def_t1`・`def_t4` | BUILD の既定。`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_TRACE_INC=1` (ログと暫定解の履歴。解き方は変えない) |
| `highs_t1`・`highs_t4` | highspy 1.15.1 (`--worker-highs`、mip_rel_gap 0・random_seed 1・parallel は既定の choose、ログあり。vshighs_20261117・losses_20261123 と同じ) |

- 親の依頼 (使用量を抑える) で 2 段に絞った (960 回の案は止めた。回し始めた分担 0 は済んだ行なしで止めた):
  1. **ふるい (計算なし、`screen.py` → `picked.json`・`screen.txt`)**: rel240c の def (3ebfad861、古い既定) と、HiGHS 1.15.1 の記録
     (vshighs_20261117・cand1113_20261112 の 4T 種 1、losses_20261123 の 1T・4T。1T の記録がない問題は 4T で代える) を突き合わせ、
     古い既定と機械の違いを見込んで広めに取る: ずらし 10 秒の比 1.3 以上 (r)、HiGHS だけ解けた (h)、両方とも時間切れで当方の主ギャップが
     HiGHS の 1.5 倍以上かつ 0.005 以上大きいか当方だけ解がない (g)。さらに bighighs で HiGHS を測った highschool1-aigio・ns1644855 (b)。
     → **53 問** (1T 50・4T 21 の印)。rest の 48 問は HiGHS の記録がなく比べられない (当方が時間切れの 44 問は screen.txt の最後に挙げる)。
  2. **取り直し**: 53 問 × {def, highs} × {1T, 4T} × 種 1・600 秒 = 212 回、ログつき、同じ問題の 4 回は同じ機械。
- ログは `logs/問題_設定.log.gz` (3 MB を超えたら最初の 4000 行と最後の 2000 行)。

## 2. 分担と手順

`plan.py 3` → `shards.json` (212 回、見積り各 7.2 時間、計 21.7 時間。見積りは rel240c の def と vshighs の HiGHS の wall)。

| 分担 | 台 |
|---|---|
| 0 | J4XT |
| 1 | GENTYPE (session_01HrNYnFVbjhdARpgwt9STYa) |
| 2 | ORBPP (session_01HrNYnHwBw6u1iyg5HbbD29) |

各台 (分担 K) の手順:
```bash
# 1. ほかの計測が動いていないこと (ps aux | grep run.py) を確かめる
# 2. 作業木 (worktree) を作り、BUILD のソースにする
cd /home/user/enomoto_solver && git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_stuck240 FETCH_HEAD     # (すでにあれば: cd して git checkout -f --detach FETCH_HEAD)
cd /home/user/es_stuck240
git checkout 706f24307 -- src python Cargo.toml Cargo.lock pyproject.toml
git diff --stat 706f24307 -- src python Cargo.toml Cargo.lock pyproject.toml   # 空であること
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache     # 問題のファイルを使い回す (なければ自動で取る)
# 3. ビルドと確かめ
pip install -e .
python -c "import highspy" || pip install highspy==1.15.1          # 1.15.1 でなければ run.py が止まる
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」(qnet1 10・mik-250-20-75-4 3615・markshare_4_0 208456)
# 4. 計測 (2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない)
timeout 6900 python analysis/stuck240_20261207/run.py K         # → res_sK.jsonl と logs/ (作業木の中)
python analysis/stuck240_20261207/prog.py                       # 進み
```
- 計測の途中でビルドし直さない。作業木の src・python を変える取り込みもしない。ソルバーは同時に 1 つ。
- 結果の取り込み (区切りごと): 本体のチェックアウトに `res_sK.jsonl` と `logs/` を写して `git add -f` で commit し、fetch + merge の後 push する
  (rebase・force-push はしない)。
- 台の再起動で機械が変わることがある (行の cpu 欄)。同じ問題の回が 2 台に分かれたら、その問題だけ `--retake=印` で取り直す
  (`python run.py K 取り直しの分担表 res_retake_印.jsonl --retake=印`)。
