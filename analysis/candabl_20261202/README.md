# candabl: 既定の候補 cand の部品の切り分け (親 HEAD5 の依頼)

rel240 (analysis/rel240_20261202 §8・summ_before.txt) で、既定の候補 cand (DEPDROP=s・ROWDOM=1・GFRST=1・VB_RELAX=1) は
問題によって def より大きく遅れ、また def で解けない問題を解いた。どの部品のせいかを分ける。

## 1. やり方

- 版: 固定の版 de61ce3414 (rel240 と同じ worktree `/home/user/es_rel240`。拡張は de61ce3414 の src で作ったもの、check_default 全部一致)。
- 設定 (cfg.py): def・cand と、pX (def に部品 X だけ足す)・mX (cand から X だけ外す)。X は D = DEPDROP=s、R = ROWDOM=1、G = GFRST=1、V = VB_RELAX=1。
- 計画 (plan.py → plan.json): 13 組 × 10 設定 = 130 回、600 秒。同じ (問題, スレッド, 種) の 10 設定は続けて回す。
  - 遅れ: cbs-cta 4T (種 1〜3)、neos-4738912-atrato 4T。
  - 1T で def だけ解けた: ns1830653・neos-4738912-atrato・gmu-35-40・netdiversion。
  - 4T で cand だけ解けた: CMS750_4・chromaticindex512-7・wachplan・gen-ip054・netdiversion。
- 回し方: worktree にこのフォルダーを写し、`timeout 6900 python run.py` (止まったら同じ命令で続きから) → res.jsonl。集計は `python summ.py`。

- 途中で親 (利用者の方針、12-03 02:09) から絞り込み: 部品が道筋を変え、その組み合わせで木が大きくなるのは道筋の揺れで、本質的な害と見なさない。
  種を足すのは「部品そのものの手間」の疑いと cbs-cta の DEPDROP=s だけ。4T で cand が解けた問題は def・cand・pX だけ (plan.py)。

## 2. 結果 (130 行、`python summ.py` → `summ.txt`)

時間は秒 (ノード数)、t は 600 秒で時間切れ。最適値の食い違いは 0。全体の表は `summ.txt`。

### 2.1 1T で def だけ解けた 4 問: 道筋の組み合わせ (手間ではない)

1T は設定の間でノード数がぴったり一致する組が多く、その問題で道筋を変える部品が読める。

| 問題 | 道筋を変えない部品 (ノード数が def と同じ) | cand が時間切れになる組み合わせ |
|---|---|---|
| neos-4738912-atrato | D・V (42943) | R と G がそろう形だけ (pR 237・pG 416 秒、R+G は 600t) |
| ns1830653 | G (16922) | D と R がそろう形だけ (pD 486・pR 375 秒、D+R は 600t) |
| gmu-35-40 | D (488698) | R・G のどちらかで 600t (pV は 515 秒) |
| netdiversion | R・G・V (89、436〜444 秒) | D を含む形は全部 600t (106〜125 ノード) |

### 2.2 手間の確かめ (道筋が同じ組の時間、種を足した組)

- 道筋が同じ (ノード数が def とぴったり同じ) 組の時間は def と同じ: atrato 1T の def・pD・pV (375・341・328 秒)、ns1830653 1T の def・pG (293・295)、
  gmu-35-40 1T の def・pD (437・442)、種 2 の def・pG (390052 ノードで 342・345)、netdiversion 1T の def・pR・pG・pV・mD (455・444・441・440・436)。
  D・R・G・V のどれも、効かない問題では手間をかけていない。
- 手間の疑いだった ns1830653 の pD (ノードあたり 1.4 倍、種 1) は、種 2・3 では def と同じ速さ (63.6・55.8 対 52.5・56.6 ノード/秒) で、道筋の違いだった。
  gmu-35-40 の pG (1.2 倍、種 1) も、種 2 で同じノード数・同じ時間、種 3 は両方 600t で同じ速さ (978 対 974 ノード/秒)。
- 唯一の一貫した手間: **D (DEPDROP=s) で netdiversion の根の LP が 2.3 倍** (root_lp_time 5.5〜6.5 → 13.4〜15.3 秒、1T・4T・D を含む 7 形すべて)。
  前処理の秒は同じ (PRETIME の total 15.3 対 15.7 秒、消す等式は 19996 本のうち 2 本)。従属な等式 2 本を消した LP の解き方が遅くなる分で、根だけの +8 秒。
  木の中のノードあたりの時間は変わらない (1T で 5.1 → 4.8〜5.7 秒/ノード) ので、1T の 600t は主に道筋 (ノードが 89 → 106〜125)。

### 2.3 cbs-cta 4T と DEPDROP=s (種 1〜6)

| 形 | 根で解けた (0 ノード) | 木に入った |
|---|---|---|
| def・mD | 6 種とも (17〜55 秒) | 0 |
| pD | 3 種 | 3 種 (167・120・139 秒) |
| cand | 4 種 | 2 種 (どちらも 600t) |

根の界は全部の回で最初から 0 (最適値)。差は暫定解の側で、D があると最初の解が悪く (def 5500〜12000 に対し pD 14500〜65000)、0 の解を見つけるのが
根に間に合わないことがある (履歴 trace)。根の LP の手間は 0.02 → 0.11 秒で小さい。種によらず一貫して D の側に出るが、仕組みはヒューリスティクスの道筋。

### 2.4 4T で cand が解けた問題: どの部品で解けたか (種 1)

- CMS750_4: def 600t → pV 172・pR 412・pD 452 秒 (pG は 600t)。この回の cand は 600t。
- wachplan: def 600t → cand 159・pR 186 秒 (R で解ける。pD・pG・pV は 600t)。
- chromaticindex512-7 (def 135・cand 134)・gen-ip054 (227・203)・netdiversion (277・516): この台では def も解けた (rel240 の def 600t は揺れ)。

## 3. 結論

- 手間による本物の害として cand から外すべき部品は**なし**。R・G・V は効かない問題で手間ゼロ、手間の疑い 2 組 (ns1830653 の D、gmu-35-40 の G) は種を足すと消えた。
- D (DEPDROP=s) だけ、一貫した差が 2 つ残る (要観察として挙げる、外す根拠にはしない):
  1. netdiversion の根の LP が 2.3 倍 (+8 秒、根だけ)。
  2. cbs-cta 4T で、最適解 0 を根で見つける道筋を 6 種中 3 種で壊す (ヒューリスティクスの道筋)。
- rel240 の大きな遅れ (cbs-cta 186 秒・atrato 586 秒) はどちらもこの台で再現せず (cand 29 秒・98 秒)、道筋の揺れ。

## 4. 既定にした (2026-12-03、利用者の判断)

親 (HEAD5) から: 利用者が承認し、cand の 4 部品 (candp の cand4) をまとめて既定にした (道筋の揺れは本質的な害ではない、という方針)。
`DEPDROP=s` の 2 つの差 (netdiversion の根の LP 2.3 倍、cbs-cta 4T で根で解ける道筋を壊す) は要観察として残す (2.2・2.3 節)。

- 変更: `env_str!` を既定つきの `env_def!` に (src/mip/solver.rs の `gfrst_on`・`depdrop`・`depdrop_struct_mode`、src/mip/mod.rs の `rowdom_mode`、
  src/mip/cuts.rs の `vb_relax`)。どれも `0`・`off` で前の形。docs/improvement_history.md に 2026-12-03 の節。
- check_default: exp-1-500-5-5 (9 → 1)・qnet1 のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
  qnet1 は、WPROD (Fd1i) の既定化を取り込んだ後の先端で 23 → 12 (取り込む前は 4 → 15)。4 つとも `=0` を引数で渡すと前の基準と全部一致する。
  取り込む前に 1 つずつ `=0` にしたとき、exp-1-500-5-5 の 9 ノードに戻るのは `GFRST=0` だけ、qnet1 は 4 つのどれでも基準に戻らなかった (組み合わせの道筋)。
- fuzz 7 本 (1・4 スレッド、`fuzz_default.sh` → `fuzz_default.out`): 誤答 0 (14 本とも bad 0・mismatches 0)。

## 5. DEPDROP=s の時間の越えの直し (2026-12-03、親の依頼)

- 症状 (Gm3w、analysis/lcg_20261202/deep/square47_*NOTE-halt_T4_s{1,2,3}.log): square47 の 4T・60 秒で 358.8〜372.5 秒。従属な等式の判定 (DEPEQ) が約 300 秒回り、結果は 0 本。
- 原因: 疎な Markowitz の消去ではなく密 QR (faer の列ピボット付き QR、途中で止められない)。等式 2252 本 × 列 95031 で密度 0.0396 が
  `DENSE_DENSITY_THRESHOLD` 0.03 を越え、密 QR に回る。ログの work 481950096624 は密 QR の見込みの手間 (列 + 1) × 行² にぴったり一致する。
- 直し (src/mip/solver.rs の `dependent_equalities`、src/presolve/redundancy.rs の `independent_equality_rows_until`、src/simplex/lu.rs の
  `independent_rows_until`、src/mip/premarg.rs の `limit`・`secs_per_tick`)。やめたら「従属なし」(全部の行を残す) と同じ扱い。新しい閾値はない:
  1. 入口で `late_skip` (前処理が期限を過ぎていれば入らない、DLSTRICT の `s`)。
  2. 止めの合図・期限 (`presolve_stop`) を、判定の前と、疎な消去ではピボット 1 つごとに見る。
  3. 密 QR は始める前に、見込みの手間 × この求解の前処理で測った手間あたりの秒 が期限までの残りの秒を超えるなら始めない。
  4. 密 QR は始める前に、得の上限 (等式の非零の和) ÷ 見込みの手間 が前処理の限界の効率 (`premarg::limit`: 成果を出した段の効率の最小、
     なければ前処理の始めからの平均) を下回るなら始めない。疎な消去には使わない (従属な行は最後の方のピボットで初めて分かるので、途中の効率は
     残りの得の見込みにならない。親の判断。疎な消去にも使うと mc11 が終わり近くで止まり 1 本を逃した)。
  5. 判定中は錠 (CACHE) を持つが、やめれば結果 (従属なし) を残してすぐ放すので、待つスレッドもすぐ返る。やめた結果もキャッシュに残す
     (同じ等式の組では期限・効率の条件は同じか厳しくなるだけ)。ログの DEPEQ の行に `stopped by 理由`。
  - 診断 `ENOMOTO_MIP_DEPEQ_NOSTOP` (`1` で止めない、`e` で効率だけ外す)。
- 確かめ:
  - square47 (60 秒): 1T 59.07 秒で返る (DEPEQ は期限を過ぎて入らない)、4T 59.38 秒 (密 QR の見込みの秒が残りを超えて始めない)。
    効率を外しても (`NOSTOP=e`) 1T 58.93 秒・4T 59.91 秒。直す前は同じ台の 4T で 341〜348 秒。
  - `depeq/scan.jsonl`: rel240 の 240 問のうち手元の 177 問を前処理の後で止めて (1T・600 秒) DEPEQ を見た。働いたのは 119 問、止めずに判定した
    問題の最大は supportcase19 の 0.77 秒。square47 のほかに重い問題はない。消した問題は 45 問 (cuanza 6564 本・jarama 5334 本・ns1644855 1・netdiversion 2 など)。
  - 疎な消去で効率の打ち切りをしていた途中の版で止まった 7 問 (`depeq/scan_DEPEQ_NOSTOP.jsonl`) は、最後の形 (`depeq/scan_v3.jsonl`) では
    nw04 (密 QR、止めなくても 0 本) のほかは最後まで判定し、本数は今の既定と同じ (mc11 1 本・cuanza 6564・netdiversion 2・ns1644855 1)。
  - check_default 6 問とも基準と一致。cargo test 454 通過・20 無視。fuzz 7 本 (1・4 スレッド) 誤答 0 (`fuzz_depeq.out`)。
- 試作 `ENOMOTO_MIP_DEPDROP` の `l` (既定オフ、定数倍の重複と 2 本の等式に出る列のグラフによる線形時間の検出) は入れたところ。比べは 6 節に書く。
