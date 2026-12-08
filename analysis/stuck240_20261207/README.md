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

## 3. 結果 (2026-12-07、212 回そろった)

3 台とも crash 0、台の変わりなし (分担 0・1 は Xeon 2.30GHz、分担 2 は 2.10GHz。同じ問題の 4 回は同じ台)。
最適値の食い違い・最適と実行不能の衝突は 0 (neos859080 の infeasible は参照どおり)。表の元は `summ.txt` (`python summ.py > summ.txt`)、
段階の数は `stages.json`、型 A の解の出どころは `src.txt` (`python src.py`)。

### 3.1 負けた問題の一覧 (候補 53 問の中。選んだ集合なので 240 問全体の比ではない)

| | 1 スレッド | 4 スレッド |
|---|---|---|
| 候補の中のずらし幾何平均の比 当方/HiGHS | 1.386 [1.192, 1.610] | 0.956 [0.821, 1.113] |
| 解けた数 当方 / HiGHS | 21 / 34 | 30 / 34 |
| 遅い (≥ 1.5 倍) | 13: neos-911970 6.5、nursesched-sprint02 5.3、neos-933966 4.5、h80x6320d 3.5、unitcal_7 3.1、neos5 2.6、neos-1582420 2.5、pg 2.5、pg5_34 2.0、neos859080 1.8、dano3_3 1.8、rococoC10-001000 1.6、physiciansched6-2 1.6 | 7: physiciansched6-2 5.4、h80x6320d 2.4、neos859080 2.0、nursesched-sprint02 1.7、dano3_3 1.6、swath3 1.5、neos-911970 1.5 |
| HiGHS だけ解けた | 14: csched008、mushroom-best、neos-1456979、neos-3216931-puriri、neos-873061、net12、ns1830653、satellites2-40、satellites2-60-fs、sct2、swath3、tbfp-network、tr12-30、traininstance6 | 6: neos-3216931-puriri、neos-873061、satellites2-40、satellites2-60-fs、sct2、tbfp-network |
| 時間切れで主ギャップ負け | 13: 50v-10、CMS750_4、cmflsp50-24-8-8 (当方は解なし)、csched007、highschool1-aigio、icir97_tension、neos-5188808-nattai、nexp-150-20-8-5、ran14x18-disj-8、rmatr200-p5、supportcase18、traininstance2、trento1 | 5: highschool1-aigio、nexp-150-20-8-5、ran14x18-disj-8、supportcase18、traininstance2 |
| (候補の中で勝った) | 3 | 9 (CMS750_4・rocI-4-11 は当方だけ解けた) |

負けは 1 スレッドに集まる (1T 40 回、4T 18 回)。4T で負けた問題は、全部 1T でも負けている。

### 3.2 時間の内訳と型

段階の秒は `summ.txt` の表 (前処理・根の LP・根の残り (カット・根の発見法・裏のカットの待ち)・木・ノード数・ms/ノード・根の閉じ・最初の解・最適に届いた時刻・
終わりの上下界・前処理の後の nnz・最大 RSS)。型の数 (主な型) と、その型の負けを HiGHS と同じにしたときの候補の中の比の掛け目:

| 型 | 1T 回 | 1T 掛け目 (解ける +) | 4T 回 | 4T 掛け目 (解ける +) |
|---|---:|---|---:|---|
| A (良い解が遅い・見つからない) | 23 | 0.767 (+10) | 7 | 0.950 (+4) |
| D (木: 根の下界は同じくらいで、木で負ける) | 15 | 0.898 (+4) | 7 | 0.973 (+1) |
| C (根のカット・発見法・根の残りが重い) | 0 | — | 3 | 0.959 (+0) |
| B (根の下界が閉じない) | 1 | 1.000 (+0) | 1 | 0.987 (+1) |
| E (前処理が遅い) | 1 | 0.994 | 0 | — |
| F・G・H (主な型として) | 0 | — | 0 | — |

(主な型は 1 つ。付く型は表の「型」欄、例えば A+B。B は付く型としては 1T 13 回・4T 6 回あり、A と重なることが多い。)

**型 A が最大。** 当方は根の下界をほぼ同じに閉じているのに、最適の解を HiGHS より遅く見つける回が多い。
- 例: neos-933966 は根で下界 318 (= 最適) を得ているが、318 の解が出たのは 351 秒。HiGHS は sub-MIP で 76 秒、根だけ (1 ノード) で終わる。
- unitcal_7 は最適に届くのが 261 秒 vs 30 秒。nursesched-sprint02 は 92 秒 vs 16 秒 (HiGHS はやはり 1 ノード)。h80x6320d は 57 秒 vs 11 秒。
- 型 A の回で HiGHS が最後の解を見つけた手 (`src.txt`) は、1T の 23 回のうち sub-MIP (L) が 13 回:
  h80x6320d、neos-1582420、neos-933966、nursesched-sprint02、pg、unitcal_7、neos-3216931-puriri、net12、satellites2-60-fs、tbfp-network、cmflsp50-24-8-8、nexp-150-20-8-5、rmatr200-p5。
  HiGHS は根のカットの間と木の中で RINS・RENS を何度も回し、そこから解が出る。
- 当方の同じ回の解は、ALNS-CP (木の中) か木の葉から出ている。当方の根の RINS は `S4_RINSRATE` の門 (固定率 0.50 未満なら飛ばす) で飛ばされることが多い。
  根の RENS は 6〜10 秒の上限で時間切れになり、解なしで終わっていることが多い (例: cvs16r128-89、neos-933966)。
- feasibility jump (J) だけで HiGHS が解を得た回: highschool1-aigio (HiGHS 11 秒、当方は最初の解が 592 秒。当方の FJ は 4.4 秒回って見つからず)。
  satellites2-40 は HiGHS が J で 7 秒、当方は最初の解が 79 秒。
- 残り (csched008、csched007、neos-1456979、ns1830653、swath3、neos-911970) は HiGHS も木 (T・B) で見つけていて、実質は D に近い。

**型 D (木) の特徴: ノードは速いが数が多い。**
- 当方のノード数は HiGHS より多い: neos5 26 万 vs 13 万、sct2 7.9 万 vs 2.1 万、csched008 9.8 万 vs 1.8 万、swath3 9.8 万 vs 1.6 万、tr12-30 10.8 万 vs 3.1 万。
- ms/ノードは当方が小さい。それでも負けるので、ノードの速さではなく探索の効き (分枝の選び方・ノードの選び方・枝刈り) の差とみる。
  bighighs の型 D の中の新しい細目として **D2「ノードは速いが数が多い」** と呼ぶ。
- ノードあたりが遅い D (従来の D) は neos-873061 (1T 43 秒/ノード、7 ノード) と satellites2 系 (4〜8 秒/ノード)。どれも根の LP が大きい問題。

**型 B (根の下界):** 根の閉じ (|根の下界 − z*| の相対) が HiGHS より大きく悪い回。
- neos-873061 0.060 vs 0.0019、icir97_tension 0.14 vs 0.002、net12 0.60 vs 0.39、nexp-150-20-8-5 0.074 vs 0.039、neos-1456979 0.065 vs 0.029、neos-911970 0.137 vs 0.045。
- neos-873061 は 1T の根の LP も 85 秒 vs 7.4 秒 (型 F も付く。4T は 16.5 vs 8.2 秒)。

**型 C (4T の根の残り):**
- dano3_3: 根の発見法の後の GAP1 u の LP プロービングに 34 秒 (1T・4T とも)。HiGHS は根だけ (1 ノード) で終わる。
- physiciansched6-2 4T: 根の残り 78 秒 vs 11 秒 (1T は 17 秒)。4T だけ根の後の「残り」が 60 秒ある。
- h80x6320d: カット 38 秒・根の発見法 24 秒 (1T)。
- tbfp-network 4T: 根の発見法が 359 秒。

**型 E・G・H:**
- E: physiciansched6-2 の前処理 6.7 秒 vs 1 秒。
- G: highschool1-aigio の前処理の後の nnz が 38.6 万 vs 29.2 万。
- H: 4T の最大 RSS が highschool1-aigio 4.4 GB、neos-873061 4.3 GB、swath3 2.4 GB (HiGHS は 0.4〜1.4 GB)。今回は負けの主因ではないが、16 GB の台では余裕が小さい。

## 4. bighighs 4 節の試作の今の位置

| 試作 | 今の位置 | 既定にできるか |
|---|---|---|
| FORCEQ_INT | 既定 (b974846a1) | 済み |
| GFRST・VB_RELAX | 既定 (cand4、12-03) | 済み |
| ROOTLP_SCALE_RACE・G5SEQ_SCALE | 既定 (264f6d60c) | 済み |
| G5SEQ_SCALE_CAP | 12-05 に既定から外した | 戻す根拠なし |
| TREE2_INTAGG (値 d) | 既定 (cand1118 から) | 済み |
| FC_TABSEL・CUTSEL_DENS・FCMIX (型 C) | 止め (使い手が bighighs 5.10 で閉じた) | いいえ |
| PRB_RESUME | 止め (使い手が閉じた) | いいえ |
| ROOTLP_SCALE_IMPROVE r・ri・r1 | 止め (使い手が閉じた) | いいえ |
| FACERENS | src にコードがない (試作されていない) | — |
| SB_NO_DEGEN_SKIP・SB_BUDGET_HIGHS (treebound、satellites2-40) | 既定は切。候補として開いたまま、240 問の計測はまだ | 計測が要る。今回 satellites2-40 は 1T・4T とも HiGHS だけ解けた (型 A・D) |
| ENOMOTO_LU_ROW_SINGLETON・ENOMOTO_LU_ELIM_SEARCH (nslp/lu、型 F) | 既定は切。NETLIB の A/B が要る | 計測が要る。今回の負けで F が主な型の回は 0 |
| LP_RESUME | 既定は切、開いたまま | 計測が要る |
| 型 A (neos-933966)・型 B (mzzv11) | 使い手が bighighs で閉じた。その後 GAP1_FFADAPT e (12-06) が neos-933966 に触れた | 今回、型 A が 1T の負けの最大の塊として出た (5 節) |

rel240c の後に既定へ入ったもの (今回の BUILD 706f24307 に含まれる): LCGTHREAD efi、LCGBANK pieqo、SYMFAST rp、ROOTFJ k、CLOSESTOP、IMPLBD_CLQ、TREE0DROP、
MCF_SKIPTRIED、GAP1_FFADAPT e、VBCLQ e、MEMGUARD_PRE mk、LCGTBL、PREMARG rdgcvs、EFFFIX、PRELCG。

## 5. 直す順の案 (平均への寄与 × 直す手間)

寄与は 3.2 の掛け目 (候補 53 問の中の比。240 問全体の比への寄与は、候補の外の問題がほぼ互角とみて、およそ (掛け目)^(53/240))。

1. **型 A の sub-MIP (1T の負けの最大の塊。掛け目 0.767、+10 問のうち sub-MIP で取れる見込みは 13 回分)。**
   HiGHS と同じく、根のカットの間と木の中で RINS・RENS を何度も回す。当方の RINS の門 (`S4_RINSRATE` 0.50) を下げ、木の中の RINS の回数を増やす。
   当方の sub-MIP の部品は既にあるので、手間は中くらい。
   最初の一歩: 上の 13 問 × 1T で、門と回数の切り替えの試作を測る (今回のログを比べる元に使える)。
2. **型 D2「ノードは速いが数が多い」(掛け目 0.898、+4)。**
   分枝の選び方・ノードの選び方の差。neos5・sct2・csched008・swath3・tr12-30 で、HiGHS の分枝 (疑似費用の信頼度・strong branching の量) と並べる。
   手間は大きく、効きも読みにくい。1 の後に回す。
3. **型 C の個別の重い段 (4T 掛け目 0.959)。**
   dano3_3 の GAP1 u LP プロービング 34 秒、physiciansched6-2 4T の根の後の 60 秒、tbfp-network 4T の根の発見法 359 秒。
   上限を付けるだけで済む見込みがあり、手間は小さい。ただし寄与も小さい。
4. **型 B (根の下界)。**
   neos-873061・icir97_tension の根の閉じの差が大きい (30〜70 倍)。カットの種類の差を調べる段から始める。手間は大きい。
   使い手が bighighs で閉じた mzzv11 とは別の問題。
5. **型 H (4T のメモリ)。**
   highschool1-aigio・neos-873061 の 4.3〜4.4 GB。負けの主因ではないので、監視に留める。

型 A を閉じるかどうかは bighighs で使い手が決めた事項なので、1 に手をつけるかは使い手の判断を仰ぐ。
