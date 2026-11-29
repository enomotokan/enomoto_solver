# HANG: heurfp の 240 問で上限を越えた 2 問 (neos-3402454-bohle・neos-2075418-temuka) (2026-11-29)

依頼 (親セッション): analysis/heurfp_20261128/s2 (ビルド bb9540475、MIPLIB 240 問・600 秒) で上限を越えた回の分類から、研磨ではない止まらない回が 2 つ。
1. neos-3402454-bohle の 1 スレッド: ログが根の randomized rounding で途切れ、900 秒で止められる (既定・heurfp の両方)。
2. neos-2075418-temuka の 1・4 スレッド: 根のカットのループの LP が期限の後も回る (601.6〜606.2 秒)。

- 機械: 4 CPU のコンテナ。土台: このブランチの 1a68da1b5。台は `scripts/run_miplib_benchmark.py --worker-ours` (`ENOMOTO_MIP_LOG=1`)。
- ログ・スタックは記録に足していない (bohle のログは 1 本 80〜150 行で、要点は下に写した)。

## 1. neos-3402454-bohle の 1 スレッドが止まらない: 原因 (事実)

- 先端 1a68da1b5 で再現: 600 秒の上限で 1000 秒たっても終わらず kill。ログの最後は `root heuristic randomized rounding: none` (ソルバーの時計で約 357 秒)。
- 次の根のヒューリスティクスは interior rounding (`Solver::interior_rounding`、src/mip/heur_ipm.rs)。gdb のスタック
  (内点法を必ず通す `ENOMOTO_T_MIP_IPM_HEUR_LPGATE_MULT=100`・上限 300 秒で再現した回の、起動から 330 秒と 520 秒):
  - 330 秒: `interior_rounding → MipLp::interior_point → crossover::interior_point → solve_box_lp_scaled → AugKkt::new → build → symbolic_with_ordering` (AMD)
  - 520 秒: 同じ所の `metis_ordering` (METIS の nested dissection)
  - 拡大系は 288 万 + 2904 次 (行 2881360 × 列 2904)。AMD に 140 秒以上、METIS に数百秒かかる。
- 並べ替え (faer の AMD・METIS) と記号分解は、中で止めの合図を見ない。見張りのスレッドがトークンを立てても戻らない
  (`ENOMOTO_IPM_G5CANCEL` は正規方程式・拡大系を**組み立てる**途中だけを見る)。
- もう 1 つ: interior rounding の壁時計の期限 (`DET1T` の `i` では予算の 10 倍の安全網) は全体の期限で切っていない。
  600 秒では 403 秒 (VB の回) に始まり、予算 27.8 秒 × 10 = 278 秒後が期限で、全体の期限を越えていた。
- 止まるかどうかは時刻しだい: 根の LP が予算 (ROOTCAP h の 1 本の上限) より長ければ interior rounding を飛ばす
  (`skipped (root LP 30.33s > budget 30.00s)`、この回は 603.1 秒で返った)。止まらなかった回は根の LP 27.80 秒・予算 27.80 秒で、飛ばさなかった。
- 4 スレッドの回 (crash、90〜103 秒) は別の件で、ここでは調べていない。

## 2. 直し (既定に入れた、止まらないのを止めるだけ)

- `ENOMOTO_IPM_ORDER_DETACH` (既定オン、`0` か `off` で前の形。src/interior_point/kkt.rs の `symbolic_with_ordering`): パターンの非零が
  `ENOMOTO_T_CHOL_ORDER_DETACH_NNZ` (既定 200 万) 以上で、このスレッドに止めの合図 (トークンか期限) があるときは、並べ替えと記号分解を別スレッドで計算し、
  5 ms ごとに `cancel::is_cancelled` を見ながら待つ。合図が立ったら待たずに `None` (内点法は失敗として戻る)。別スレッドは計算を終えてから結果を捨てる
  (その間 1 コアとメモリを使う)。計算の中身と選び方 (AMD と METIS を同時に計算するかは呼んだスレッドの rayon のスレッド数で決める) は前と同じなので、
  期限の前に終わる回の結果は前と同じ。
- `ENOMOTO_MIP_IPM_HEUR_GDL` (既定オン、`0` か `off` で前の形。src/mip/heur_ipm.rs): interior rounding の内点法の壁時計の期限を全体の期限までにする。
  道筋が変わるのは、内点法が全体の期限を越えて回る回だけ。

## 3. 確かめ

| 確かめ | 結果 |
|---|---|
| bohle 1 スレッド・300 秒・内点法を必ず通す (直す前は 520 秒でも METIS の中) | 300.47 秒で返る (`G5CANCEL: stopped in ordering`、interior rounding は 38.76 秒で失敗として戻る) |
| bohle 1 スレッド・600 秒・内点法を必ず通す (直す前は 1000 秒で kill) | 600.55 秒で返る (求解 600.09 秒、並べ替えを期限でやめて interior rounding は 184.98 秒で失敗として戻る) |
| temuka 1 スレッド・600 秒 (直す前のビルド) | 600.23 秒・602.15 秒 (3 節) |
| cargo test | 428 通る (既定、`ENOMOTO_T_CHOL_ORDER_DETACH_NNZ=1` でも) |
| check_default | 全部一致 |
| fuzz 7 本 (`ENOMOTO_T_CHOL_ORDER_DETACH_NNZ=1` で分離の経路を全部の内点法で通す) | 誤答 0 |
| LP fuzz (同じ環境変数): auto 1000・ipm_crossover 500 | 誤答 0 |

## 4. neos-2075418-temuka: 止まらないのではない (事実)

- 先端で 1 スレッド 600 秒を 2 回: 602.15 秒・600.23 秒 (heurfp の 240 問では 1 スレッド 604.1 秒・4 スレッド 601.6 秒)。
- 壁時計の印つきの回: 根のカットのループの 3 ラウンド目の LP (CUTLPCAP a のカットを減らした解き直し) が期限 (求解の 600 秒) で TimeLimit になり、
  その後カットを外して解き直す LP (1 反復 0.90 秒) と終わりの処理で約 1.2 秒越える。期限を見ずに回り続ける所はない。
- 越える数秒は、根の LP 1 本が数十〜百秒かかる問題 (35 万行・列 12 万、根の LP 165 秒) で、期限で止まった後の後始末の LP 1 本の分。直していない。
