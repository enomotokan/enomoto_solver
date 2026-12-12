# TRGAIN: 木の中の再スタートの守り R の代わりの入口の 3 腕比べ (HEAD5 の 2026-12-12 の依頼)

背景は analysis/worse_dual_20261211/README.md の 8 節。graphdraw-domain の 0.2.1 からの後退は、TREEEFF の `f` の既定化 (12-09) で
木の中の再スタートが守り R に止められるようになったため。`f` は wachplan などの再スタートの害を止めた (analysis/treef_20261209)。

## 腕 (analysis/rootlpp_20261209/run.py の CFGS)

- `D`: 今の既定 (TREEEFF=rpshgf)。
- `Fno`: `ENOMOTO_MIP_TREEEFF=rpshg` (`f` なし)。
- `TR`: `ENOMOTO_MIP_TRGAIN=r` (f のまま、守り R の代わりに「木の秒が根のやり直しの秒 × S に届くまで止め、S を再スタートの後の木の
  速さで学ぶ」入口。src/mip/trgain.rs)。

## 分担 (どれも OPENBLAS_NUM_THREADS=1、計測の間はビルドしない)

| 分担 | 問題 | スレッド | 上限 | 種 | 結果のファイル | 見込み |
|---|---|---|---|---|---|---|
| 1 | P58 + lcgproof (69 問) | 1T | 60 秒 | 1 | res_t1_s1.jsonl | 約 3.5 時間 |
| 2 | P58 + lcgproof (69 問) | 4T | 60 秒 | 1 | res_t4_s1.jsonl | 約 3.5 時間 |
| 3 | 再スタートの組 rst (下) | 4T | 300 秒 | 1・2 | res_rst_t4.jsonl | 約 3.5 時間 |
| 4 | 再スタートの組 rst | 1T | 300 秒 | 1 | res_rst_t1.jsonl | 約 1.8 時間 |

rst = wachplan・neos-911970・mc11・eil33-2・csched008・rococoC10-001000 (analysis/treef_20261209 の組) と graphdraw-domain。

回し方 (リポジトリの根から、分担 1 の例。結果まで出た組は飛ばすので、止まったら同じ行で続きから):

    export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1
    RP_OUT=../trgain_20261212/res_t1_s1.jsonl python analysis/rootlpp_20261209/run.py D,Fno,TR 1 1 60
    # 分担 3: RP_PROBS=wachplan,neos-911970,mc11,eil33-2,csched008,rococoC10-001000,graphdraw-domain RP_OUT=../trgain_20261212/res_rst_t4.jsonl python analysis/rootlpp_20261209/run.py D,Fno,TR 4 1,2 300

集計: `python analysis/rootlpp_20261209/summ.py <結果> D TR 60` (と `D Fno`)。

## 進み

- H7if の台で分担 1 から回す (LCGZERO の 4T の取り直しの後)。分担 2〜4 は rel240d の台が空き次第。

## 分担 1 の結果 (1T・60 秒・種 1・69 問、H7if、e81378962)

| 比べ | 時間の比 (幾何平均, 95% 区間) | 解けた数 | 根の下界 上/下 | 食い違い |
|---|---|---|---|---|
| TR/D | 1.010 [0.998, 1.023] | D 51 / TR 50 | 2 / 2 | 0 |
| Fno/D | 1.007 [0.998, 1.016] | D 51 / Fno 50 | 1 / 3 | 0 |

- 解けた数の差: TR は neos-2978193-inde を落とす (D 57.7 秒 → 60 秒切れ、境目)。Fno は 30n20b8 を落とす (D 51.8 秒 → 切れ。30n20b8 は 4T でも 11〜50 秒とぶれが大きい)。
- 遅くなったもの: TR は roll3000 1.41・eil33-2 1.35・timtab1 1.23、Fno は eil33-2 1.30・timtab1 1.21・30n20b8 1.13。どちらでも eil33-2 と timtab1 が遅い (再スタートの組に入る問題)。
- 60 秒の 1T では、どちらの腕も既定との差は区間の中 (害なし・得もなし)。f を外すかどうかの決め手は分担 3・4 (rst の 300 秒) に任せる。

## f を既定から外す (2026-12-12、利用者の判断、HEAD5 の依頼)

3 腕比べ (1T P58+lcgproof TR 1.010・Fno 1.007、4T TR 1.003・Fno 0.985、4T rst TR 0.982・Fno 0.981、1T rst TR 1.038・Fno 1.033、
graphdraw-domain の下界は Fno・TR とも既定より上) から、`ENOMOTO_MIP_TREEEFF` の既定を `rpshgf` → `rpshg` にした (`=rpshgf` で前の形)。
TRGAIN (TR) は既定に入れず、試作のまま残す。

確かめ (H7if、既定を変えた版):

- check_default: 全部一致 (基準の取り直しは要らない。check_default の問題では f の判定が効かない)。
- fuzz 一式 (fuzzthreads 1T・4T、domcol 2000 問 1T・4T、symrestart 300 問 1T・4T): fuzz_d_t1.out・fuzz_d_t4.out・fuzz_symrestart_d.out。
  全部 bad 0 (fuzz_tiny・fuzz_tiny2 の refbad 1 は HiGHS 1.16.1 の既知の誤り)。symrestart 1T・4T bad 0。
- P58 1T・種 1・60 秒を 2 回 (res_det_a.jsonl・res_det_b.jsonl、fuzz と同じ台で並べて回した): 両方で解けた 44 問のうち 43 問は
  ノード数・目的値・最初の解がすべて一致。**eil33-2 だけノード数がずれる** (6311 / 6319、目的値は同じ 934.007916)。
  - eil33-2 は f のもとでは木の中の再スタートを止められていた (前の決定性の確かめ res_detrr2*_a/b ではどれも 5102 ノード)。
    f を外すと 1900 ノードで再スタートが通り、その後の木がずれる。ログの出来事の並び (前処理・根・再スタートの判定と中身) は
    時刻を伏せると同じで、ずれは再スタートの後の木の中にだけ出る (4407 / 4409 ノード)。
  - 切り分け (各 2 回): `TREEEFF=rpsg` (h なし) 5783 / 6303、`=rphg` (s なし) 6635 / 6740 でずれる。`=rshg` (p なし) は 6309 / 6309 で一致したが、
    **これは偶然だった** (訂正): 3 回ずつ回し直すと (eil33_rep.txt) `=rshg` 6323・6309・6305、既定 6303・6305・6305、既定で時間の上限 1000 秒
    6307・6309・6323 で、どれもずれる。`p` (`tree_carry`) が変えるのは再スタートの後に返す下界だけで、擬似費用・カットの持ち越しは
    `RSTLOOSE` の `c`・`p` (既定) で p の有無によらず行われる。時間の上限によらないので、残り時間に比例する予算でもない。
  - LCGBANK の回 (34 行) は 2 回で予算・秒まで同じで、30n20b8 の型 (木の中の LCGBANK が予算の 10 倍の壁時計を使う) ではない。
  - ずれは f を外したことで前からあった道筋 (木の中の再スタートの後) が表に出たもの (f の外し自体の誤りではない)。
  - **元 (特定、eil33/summary.txt)**: HiGHS 式の衝突解析 (`add_conflicts_multi_body`) の休みの判定
    「解析の秒 `multi_secs` > `ENOMOTO_T_MIP_CONFLICT_TIME_FRAC` (0.1) × 経過の秒 + 0.05 なら解析を飛ばす」が**壁時計**で決まる。
    eil33-2 は解析に約 2.2 秒 / 22 秒で 1 割の際にあり、飛ばす回が回ごとに変わる (呼び 2248 回で学んだ衝突 387・419・492 本)。
    衝突スコアが変わり、同じ値の列の同点の分け方 (例: 子の解きのノード 3727 で列 2728 / 456、値 0.049073) が変わって木が分かれる。
    - `ENOMOTO_MIP_SBTRACE` で分枝の並びを比べると、根から再スタート、その後の子の解きの数千ノードまで同じで、同点の候補の選びで初めて分かれる。
    - `ENOMOTO_T_MIP_CONFLICT_TIME_FRAC=1e9` (休みなし) では 3 回とも 6305 ノード・衝突 509 本で一致。
    - `LCGBANK=0` では 6307・6307・6305 でずれる (LCGBANK の型 (30n20b8) ではない)。子の時間の上限を元の 60 秒のまま渡しても (試しのビルド) 6305・6311・6315 でずれる。
    - 再スタートの後に出るのは、子の解きの `start` が再スタートで始め直されて経過の秒が小さく、際に乗りやすいため。
  - 直し方の案: 休みの判定を手間 (ticks) で比べる (解析の手間 ÷ 求解の始めからの手間)。DET1T と同じ考え方。既定の振る舞いが変わる (際の問題で
    飛ばす回が変わる) ので、利用者の判断を待つ。

## 衝突解析の休みの判定を手間で比べる (2026-12-12、HEAD5 の依頼、今日の他の 1T の決定性の直しと同じ扱い)

- 変えたこと (src/mip/solver.rs の `add_conflicts_multi_body`): 1 スレッドの手間の時計 (`ENOMOTO_MIP_DET1T` の `k`、`rr2_det`) のときだけ、
  休みの判定を「解析の手間 > 0.1 × 求解の始めからの手間 + 0.05e9」で見る。手間はどちらも `ticks::work_clock` (衝突解析の索引・説明の項を
  LCG の外でも数える時計。`ticks::total` には解析の手間が入らず 0 になるので使わない)。4T は今のまま (壁時計)。
  `ENOMOTO_MIP_CONFLICT_REST_WALL=1` で前の形。終わりの行 `conflict analysis (HiGHS style)` に解析の手間 (tick-s) を足した。
- 注意: work_clock で見た解析の手間は壁時計よりずっと小さい (eil33-2 は 2.5〜3 秒に対して 0.297 tick-s)。1T では休みがほとんど入らない
  (eil33-2 は休みなしの形 (`CONFLICT_TIME_FRAC=1e9`) と同じ 509 本の衝突)。
- 確かめ:
  - eil33-2 1T 60 秒を 4 回並べて: 4 回とも 6305 ノード・衝突 509 本 (直す前は 6303〜6323)。
  - P58 1T 種 1 60 秒を 2 回 (res_cf_a/b.jsonl): 両方で解けた 41 問はノード数・目的値・最初の解がすべて一致。
  - P58 1T の時間比 (res_cf_w.jsonl が前の形 CW): D/CW 1.001 [0.991, 1.009]、解けた CW 42 / D 41 (pk1 が CW 58.1 秒・D 60 秒切れ、際)。中立。
  - check_default: 全部一致 (基準は変わらない)。
  - fuzz 一式 1T・4T・symrestart: すべて bad 0 (fuzz_c_*.out、tiny の refbad 1 は HiGHS 1.16.1 の既知の誤り)。cargo test は push_checked で通した。
