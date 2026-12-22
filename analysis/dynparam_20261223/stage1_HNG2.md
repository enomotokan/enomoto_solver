# 段 1 の一覧 (HNG2 の分担: 前処理・プロービング・LCG の前処理の回、根の段の流れ・再スタート、解探し・サブ MIP・FJ・ALNS)

- 入力は `raw.tsv` の分担 HNG2 の 800 件のうち、LP (src/simplex/crossover.rs・src/interior_point/) の 141 件を FVQq に回した残り 659 件。
  3 つに分けて、関数とそれを囲む条件を読んで既定で通る道かを判定した (コードは変えていない)。判定の規則は README の 2 節。
- 載せた行: A (solver.rs) 85 行、B (前処理系) 78 行、C (解探し系) 68 行。候補表の外で見つけた裸の数・const も足してある。
- 種類ごとの行数: A は eff 40・th 27・stall 12・w 5・safe 1、B は eff 36・th 13・stall 11・w 4・safe 13・tol 1、C は eff 43・th 14・stall 8・w 3。
- 判定で効いた点 (既定の道で値が置き換わるもの):
  - 外側の最初の根のサブ MIP は、既定の `SUBMIP_HIGHS=-s` の `t` で壁時計の上限が「残り時間 × 1」になる。ただし 1T では TICKS の `u` (既定) の手間の期限
    min(`SUBMIP_TIME_FRAC` 0.07 × 残り, `SUBMIP_TIME_MAX` 6) が先に効く (heuristics.rs 2501-2507。段 2 で確かめ: 解の難しい問題の根のサブ MIP の TimeLimit 42 本が
    全部 6.0 手間秒で止まっていた)。4T の並列のサブ MIP は手間の期限を使わず残り時間で回る。1T と 4T で効く上限が違う (段 2 で訂正、2026-12-23)。
  - RSTLOOSE の `t` (既定) で、`RESTART_FAC`・`EARLY_RESTART_FRAC` は `RESTART_FIRST_FAC` (0.01) に置き換わる。
  - PRELCG `APQJUK` (既定) で PRECHAIN は `ebLib` になり、ROOTFJ `k` と合わせて `FJ_NOSOL_FRAC` は使われない。
  - `HEUR_ROLE_TRIGGER` 既定 `mu` で `HEUR_TRIG_*` は判断に使われない。
  - `ENOMOTO_MIP_PRESOLVE_WORK` (既定) で、前処理の中の時間の上限 (SYM_TIME・PROBE_ADAPT_TIME・CLQPRB_TIME・EQUIV2_TIME など) は手間の上限の 10 倍の安全網。
    実際の打ち切りは手間の上限の方。ただし成分分解の同型の検出の SYM_TIME (compsplit.rs:246) と HNFPRE_SECS は壁時計の上限がそのまま効く (1T の決定性に響く)。
- 注と値が食い違うもの: `SUBMIP_NOSOL_CAP` (注は既定 0 = 使わない、値は 250 で効いている)、`ROOT_OBJ_PROBE_PASSES` (注は 1、値は 3)、`OBJPROBE` (注は既定で使わない、env_def の既定は `rpc`)。
- FVQq から回ってきたもの (主の木は既定の DFSBB=2 で使わず、サブ MIP の木でだけ効く): `PLUNGE_QUOT` 0.25・`SIBLING_QUOT` 0.25・`PLUNGE_NODES_DIV` 10・`PLUNGE_NODES_MAX` 1000・
  `BB_EVERY` 10・`BB_EVERY_INC` 4・`PROOF_BB_EVERY` 1・`PLUNGE_DEPTH_MAX` 200・`SUBMIP_STALL` 12 (solver.rs の 21911-21975・27016-27042・25072 付近、行は 2026-12-21 の作業木)。種類は stall・eff、対象は ○。
- 分担 `?` の 884 件: LP (params.rs の単体法の const・interior_point・simplex) の約 390 件を除いた 495 件から、この分担に当たる 69 件を D に拾った。
  分担のどちらにも書かれていないもの: 記憶の見張り (MEM2_FRAC・MEMCAP_* 6 件、どれも safe) は分担外として D に入れていない。
  `GR_AUTO_MIN_FRAC` (mod.rs:398) はカット (FVQq) と再スタート (HNG2) の両方で使う。どちらに置くかは FVQq と決める。
- 注と値の食い違いを D でもう 1 つ: `RSTCRIT_NNZ` 0.05 (solver.rs:39642) は注では試作だが、env_def の既定 `n` で再スタートの判定に効いている。

## A. 根の段の流れ・再スタート・解探しの呼び出し (src/mip/solver.rs)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_MIP_ROOTRESTART2 | src/mip/solver.rs:7615 | `mew` | 根の再スタートの判定を固定の割合でなく「縮む分と再スタートの手間の比べ」にする (`e`) など | M (analysis/wachplan_20261219 7.4 節) | th | ? | GcYE が直し中。載せるだけ。`e` が入なので根の終わりの判定 (maybe_restart) では下の RESTART_FIRST_FAC は記帳・REGPROBE の印にしか使われない |
| ENOMOTO_T_MIP_RESTART_FIRST_FAC | src/mip/solver.rs:7636 (rst_fac)、39535 (restart_expected)、39593 (proto_restart_ok)、40395 (maybe_restart) | 0.01 | 再スタートするのに要る新たな固定の割合 (整数列に対する) | H (HiGHS の 2.5% を緩めたもの)・M (analysis/restart_thr_20261031.md 1 節) | th | ○ | RSTLOOSE の `t` (既定) で、2 回目以降 (`RESTART_FAC` 0.025)・早めの再スタート (`EARLY_RESTART_FRAC` 0.025)・TREEEFF `g` の期待の得 もこの値に置き換わる。実際に効くのは早めの再スタート (proto_restart_ok) と ROOTSTOP の見込み (restart_expected)。根の終わりは RR2 の `e` が先 |
| ENOMOTO_T_MIP_MAX_RESTARTS | src/mip/solver.rs:8581 | 4 | 再スタートの回数の上限 | N | stall | ○ | 根・木の中の再スタートの両方の上限 |
| ENOMOTO_T_MIP_SUBMIP_TIME_FRAC | src/mip/solver.rs:9701 | 0.07 | サブ MIP 1 本の時間の上限 = 残り時間 × この割合 | N | eff | ○ | 木の中の LNS の 1 回の上限・役のスレッドの CALL_MAX でさらに頭打ちされる |
| ENOMOTO_T_MIP_SUBMIP_TIME_MAX | src/mip/solver.rs:9702 | 6.0 | サブ MIP 1 本の時間の上限の最大 (秒) | N | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROBUST_FJ_FRAC | src/mip/solver.rs:12511 | 0.15 | 根の暫定解なしのときのやり直しの FJ+Local-MIP の持ち時間 = 残り × この割合 | M (analysis/robust_20261114.md) | eff | ○ | ROBUST `g` (既定)。暫定解がないときだけ |
| ENOMOTO_T_MIP_ROBUST_FJ_SECS | src/mip/solver.rs:12515、12516 | 6.0 | 同上の秒の上限 (時間上限なしのときはこの秒) | M (analysis/robust_20261114.md) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROBUST_FJ_FEAS_FRAC | src/mip/solver.rs:12511 | 0.5 | 実行可能性問題 (目的 0) のやり直しの FJ の持ち時間の割合 | M (ns1116954 の例、記録の path なし) | eff | ○ | 目的 0 の問題だけ。FEAS_NORETRY (既定) で早めの探索が空振りなら回さない |
| ENOMOTO_T_MIP_ROBUST_FJ_FEAS_SECS | src/mip/solver.rs:12515 | 30.0 | 実行可能性問題のやり直しの FJ の秒の上限 | M (analysis/hang_20261117/README.md 10・14 節) | eff | ○ | 同上 |
| robust_fj_retry:0.1 | src/mip/solver.rs:12529 | 0.1 | やり直しの FJ の上限がこの秒以下なら回さない | N | th | ? | 裸の数 |
| ENOMOTO_T_MIP_FJ_FEAS_FRAC | src/mip/solver.rs:17761 | 0.5 | FJ のスレッドを実行可能性問題では時間上限のこの割合まで回す | N | eff | ○ | FJ のスレッドは 2 スレッド以上 (4T だけ) |
| ENOMOTO_T_MIP_ROOTCAP_EACH | src/mip/solver.rs:19632、19643 | 1.0 | 根のヒューリスティクス 1 本の上限 = 根の LP の重さ (手間の秒) × この倍率 (と重み a の項) | M (analysis/biglp_20261121 7 節) | eff | ○ | ROOTCAP `k`・SMOOTH (既定)。上限は重み w = a/(a+b) で割る形で、根の LP の重さに既に連動 |
| ENOMOTO_T_MIP_ROOTCAP_EACH_TL | src/mip/solver.rs:19632、19642 | 0.02 | 同上の時間上限の項 (時間上限 × この割合) と重みの b | M (analysis/biglp_20261121 7.6・7.7 節) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROOTCAP_EACH_MIN | src/mip/solver.rs:19641、19649 | 1.0 | 1 本の上限の下限 (秒)、late の下限 | M (analysis/biglp_20261121) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROOTCAP_REM | src/mip/solver.rs:19645 | 0.15 | 根のヒューリスティクス全体の上限の頭打ち = 残り × この割合 (暫定解あり) | M (analysis/biglp_20261121) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROOTCAP_REM_NOINC | src/mip/solver.rs:19645 | 0.25 | 同上 (暫定解なし) | M (analysis/biglp_20261121) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROOTCAP_TOT_TL | src/mip/solver.rs:19646 | 0.05 | 根のヒューリスティクス全体の上限の時間上限の項 | M (analysis/biglp_20261121) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ROOTCAP_TOT | src/mip/solver.rs:19646 | 2.0 (`k`) | 根のヒューリスティクス全体の上限 = 根の LP の重さ × この倍率 | M (analysis/biglp_20261121) | eff | ○ | 同上。`k` でないときは 20 |
| ENOMOTO_T_MIP_ROOTCAP_LATE | src/mip/solver.rs:19649 | 1.0 | 期限の後に始めるものの 1 本の上限 (根の LP の重さ × この倍率) | M (analysis/biglp_20261121) | eff | ○ | 同上 |
| ENOMOTO_MIP_RENS_LPBC_MAX_DEPTH | src/mip/solver.rs:20006 | 1 | 「RENS (LP before cuts)」を回すサブ MIP の入れ子の深さの上限 | M (analysis/submip_where_20261101.md・rens_depth3_20261101.md) | th | ? | 名前が `ENOMOTO_T_` でない tunable。18915 の同名は試作 ROOTPAR_PH の枝なので除いた |
| ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP | src/mip/solver.rs:21916 | 250 | 解を 1 つも見つけないサブ MIP をこのノード数で止める | M (analysis/submip_nodes_20261101.md) | stall | ○ | 注は「既定 0 = 使わない」と書くが値は 250 で既定で効く。SERIAL (既定) で別スレッドの並列のサブ MIP は除く |
| ENOMOTO_T_MIP_SUBMIP_STALL | src/mip/solver.rs:22190 | 12 | サブ MIP の中で打ち切り値を越えるノードがこの回数続いたら止める (停滞) | M (analysis/mip_primal_weakness_20261016.md) | stall | ○ | サブ MIP の中だけ |
| ENOMOTO_T_MIP_LNS_TIME_MIN | src/mip/solver.rs:23936、41839 | 0.02 | 木の LNS の時間の取り分の下限 (経過の割合) | N | eff | ○ | 取り分は成功率で 0.02〜0.10 に動く (成果連動)。1T の外側は ALNS-CP の `b` (alns_budget_frac) の下端として使う (既に動的) |
| ENOMOTO_T_MIP_LNS_TIME_FRAC | src/mip/solver.rs:23936 | 0.08 | 同上の幅 (成功率に掛ける) | N | eff | ○ | 4T・サブ MIP・暫定解なしの道で効く。1T の外側は alns_budget_frac に置き換え |
| ENOMOTO_T_MIP_HEUR_ROLE_FRAC | src/mip/solver.rs:7034、41840 | 0.25 | 4T: ヒューリスティクス役のスレッド数 = スレッド数 × この割合。1T: ALNS-CP の取り分の上端 | M (40 問 4T 60 秒の計測、注の中。path なし) | eff | ○ | 1T では alns_budget_frac の上端 (既に動的)。23953・23962 (HEUR1T・HEUR_ADAPT の試作) と 43617 (HYBRID の試作) は除いた |
| ENOMOTO_T_MIP_HEUR_ROLE_MIN_THREADS | src/mip/solver.rs:7031 | 4 | このスレッド数以上でヒューリスティクス役を分ける | M (同上) | th | ○ | 4T だけ |
| ENOMOTO_T_MIP_LNS_FREQ | src/mip/solver.rs:24004 | 50 | 木の LNS を何ノードおきに呼ぶか | N | eff | ○ | 予算 (取り分) の判定と組 |
| ENOMOTO_T_MIP_HEUR_ROLE_LPX_EVERY | src/mip/solver.rs:24010 | 8 | ヒューリスティクス役に待ち行列のノードの LP 解を渡す間隔 (ノード) | N | eff | ? | 4T だけ |
| ENOMOTO_T_MIP_LNS_CALL_MIN | src/mip/solver.rs:24085、24107、41859 | 0.3 | 木の LNS 1 回の上限の下限 (秒、外側は手間に換算)。alns_rates の仮の 1 回の手間 | N | eff | ○ | 外側は TICKS `n` (既定) の手間の道。5977 (試作 TREERENS) は除いた |
| run:2.0 (LNS 1 回の上限) | src/mip/solver.rs:24085 | 2.0 | 外側の木の LNS 1 回の上限 = 予算の残り (手間) × 2 | N | eff | ○ | 裸の数。LNS_CALL_MULT と同じ意味だが外側の手間の道では裸。上の行の 10.0 倍 (24086) は秒の安全網 |
| ENOMOTO_T_MIP_LNS_CALL_MULT | src/mip/solver.rs:24107 | 2.0 | 木の LNS 1 回の上限 = 予算の残り × この倍率 (秒の道) | N | eff | ○ | 秒の道はサブ MIP の中の木だけ (外側は TICKS `n` の道)。24001 (HO1_LNSBANK の試作) は除いた |
| ENOMOTO_T_MIP_TREE_HEUR_DIV_INC | src/mip/solver.rs:26523 | 2 | 木を分け合うとき、LNS・ダイビングを回すスレッドの数 = スレッド数 / この値 (打ち切り値あり) | N | eff | ○ | 4T だけ。役のスレッドが就いている間は木のスレッドは回さない |
| ENOMOTO_T_MIP_TREE_HEUR_DIV_NOINC | src/mip/solver.rs:26523 | 2 | 同上 (打ち切り値なし) | N | eff | ○ | 4T だけ |
| heur_role_mine:0.25 | src/mip/solver.rs:26553 | 0.25 | ヒューリスティクス役の起動の判定をする間隔 (秒) | N | eff | ? | 裸の数。4T だけ。壁時計 |
| ENOMOTO_T_MIP_HEUR_TRIG_ALPHA | src/mip/solver.rs:26663 | 0.3 | 木の完了率の進む速さの指数平滑の重み | N | w | ? | 4T だけ。役の判定 (限界効用) の材料 |
| heur_trigger_eval:0.5・1.0 | src/mip/solver.rs:26661、26683 | 0.5 秒・1.0 秒 | 速さを測る最小の間隔、温まりの最小の木の秒 | N | th | ? | 裸の数。4T だけ |
| ENOMOTO_T_MIP_HEUR_TRIG_NOLIMIT_MULT | src/mip/solver.rs:26678 | 10.0 | 時間上限がないとき「残り」= 木の経過 × この倍率 | N | th | ? | 時間上限なしのときだけ。4T だけ |
| ENOMOTO_T_MIP_HEUR_TRIG_WARM_FRAC | src/mip/solver.rs:26684 | 0.05 | 役の判定を始めてよい木の経過の割合 (全体の時間に対する) | N | th | ○ | 4T だけ。TRIG_NODES (100、候補表の外) と組 |
| ENOMOTO_T_MIP_HEUR_MU_LAMBDA | src/mip/solver.rs:5265、5280 | 0.8 | LNS の価値 (証明・主解への寄与) の指数移動平均の重み | M (heur_role_count の注の 40 問の計測) | w | ○ | 4T だけ。限界効用 (成果連動) の仕組みの中 |
| ENOMOTO_T_MIP_HEUR_MU_HYST | src/mip/solver.rs:26720 | 0.5 | 役に就いている間はしきい値をこの倍に下げる (行き来を防ぐ) | 同上 | th | ○ | 4T だけ。成果連動の中 |
| ENOMOTO_T_MIP_HEUR_MU_PRIMAL | src/mip/solver.rs:26727 | 0.002 | 主解への寄与 (毎秒のギャップの割合) のしきい値 | 同上 | th | ○ | 4T だけ。成果連動の中 |
| ENOMOTO_T_MIP_HEUR_MU_KAPPA | src/mip/solver.rs:26743 | 1.0 | 証明への寄与を木の 1 スレッドの速さ × κ と比べる | 同上 | w | ○ | 4T だけ。成果連動の中 |
| ENOMOTO_T_MIP_HEUR_MU_STAGNANT | src/mip/solver.rs:26744 | 4.0 | 完了の予測が残りのこの倍以上なら木が停滞とみなす | 同上 | th | ○ | 4T だけ。成果連動の中 |
| ENOMOTO_T_MIP_HEUR_MU_MIN_OBS | src/mip/solver.rs:26745 | 3 | 木の LNS の観測がこの数未満なら主解の側を価値ありとする | 同上 | th | ○ | 4T だけ。26734 は FOCUS=auto のときだけなので除いた |
| ENOMOTO_T_MIP_HEUR_MU_ROLE_MIN_OBS | src/mip/solver.rs:26752 | 10 | 役のスレッド自身の観測がこの数未満なら価値ありとする | M (analysis/bppc408_20261023.md) | th | ○ | 4T だけ。ROLE_OBS (既定) の中 |
| ENOMOTO_T_MIP_HEUR_ROLE_PATIENCE | src/mip/solver.rs:27062 | 20 | 役の LNS が続けてこの回数改善しなければ木に戻る | N | stall | ○ | 4T だけ |
| ENOMOTO_T_MIP_HEUR_ROLE_CALL_MAX | src/mip/solver.rs:27064 | 5.0 | 役の 1 回のサブ MIP の時間の上限 (秒) | N | eff | ○ | 4T だけ |
| ENOMOTO_T_MIP_HEUR_ROLE_COOLDOWN | src/mip/solver.rs:27148、27163 | 5.0 | 役から木に戻った後、役に戻れるまでの秒 (戻るたびに倍) | N | stall | ○ | 4T だけ。壁時計 |
| ENOMOTO_T_MIP_GAP1_PROBE_TIME_FRAC | src/mip/solver.rs:35581 (rootlpp_probe)、35760 (rlpp_helper) | 0.1 | 根の後の打ち切り値つき LP プロービングの時間の上限 = 時間上限 × この割合 | N | eff | ○ | ROOTLPP `twx` (既定) の道。止めるのは STAGEEFF の `r` (成果 ÷ 手間、既に動的)。`t` の手伝いは空きコアがあるとき (4T) |
| ENOMOTO_T_MIP_GAP1_PROBE_ITERMULT | src/mip/solver.rs:35582、35761 | 2.0 | 子の LP 1 本の反復の上限 = この倍率 × max(根の LP の反復 / 10, 100) | N | eff | ○ | 同上 |
| rootlpp_probe:/10・100 | src/mip/solver.rs:35583、35761 | 10・100 | 子の LP の反復の上限の基準 (根の LP の反復 / 10、下限 100) | N | eff | ? | 裸の数。ITERMULT と組 |
| root_obj_probe ほか:300.0 | src/mip/solver.rs:35581、36681、36765 | 300 秒 | 時間上限がないときに割合を掛ける基準の秒 | N | eff | ? | 裸の数。時間上限なしのときだけ |
| ENOMOTO_T_MIP_ROOT_OBJ_PROBE_TIME_FRAC | src/mip/solver.rs:36681 | 0.2 | 根の打ち切り値つきプロービングの時間の上限 (時間上限の割合) | H (HiGHS の separateImpliedBounds の写し、値は N) | eff | ○ | |
| ENOMOTO_T_MIP_ROOT_OBJ_PROBE_GIVEUP | src/mip/solver.rs:36682 | 200 | 最初のこの列数で固定が 0 ならやめる | N | stall | ○ | ROBUST `p` (既定) で外側の根では候補数 × ROBUST_OBJP_FRAC まで延びる |
| ENOMOTO_T_MIP_ROOT_OBJ_PROBE_MAX_GAP | src/mip/solver.rs:36683 | 0.05 | 暫定解と根の LP の相対ギャップがこれ以下のときだけ回す | N | th | ○ | |
| ENOMOTO_T_MIP_ROOT_OBJ_PROBE_MIN_CANDS | src/mip/solver.rs:36684 | 500 | 候補の列がこれ以上あれば (ギャップの門を外して) 回す | N | th | ○ | |
| ENOMOTO_T_MIP_ROOT_OBJ_PROBE_PASSES | src/mip/solver.rs:36685 | 3 | 固定が出たのに証明に届かなければ候補をこの回数まで回り直す | M (hypothyroid-k1 の例、path なし) | stall | ○ | 注 (37137) は「既定 1」と書くが値は 3 |
| ENOMOTO_T_MIP_ROBUST_OBJP_FRAC | src/mip/solver.rs:37149 | 0.25 | 外側の根では見切り (GIVEUP) を候補数のこの割合まで延ばす | M (analysis/robust_20261114.md) | stall | ○ | ROBUST `p` (既定) |
| ENOMOTO_T_MIP_OBJPROBE_RR_ROUNDS | src/mip/solver.rs:36780 | 10 | 根のカットのループの乱択丸めを回すラウンドの上限 | M (analysis/objprobe_20261113.md) | stall | ○ | OBJPROBE `rpc` (既定。注は「既定では使わない」と古いまま) |
| ENOMOTO_T_MIP_OBJPROBE_RR_TIME_FRAC | src/mip/solver.rs:36781 | 0.02 | 乱択丸めの時間の合計の上限 (時間上限の割合) | M (同上) | eff | ○ | 同上。手間で数える (DET1T `o`) |
| ENOMOTO_T_MIP_OBJPROBE_RR_GAP | src/mip/solver.rs:36782 | 0.02 | 暫定解の相対ギャップがこれを超える間だけ乱択丸めを回す | M (同上) | th | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_RR_WORK | src/mip/solver.rs:36792 | 200 | 乱択丸めの伝播の手間の上限 (× 非零数) | M (hypothyroid-k1 の例) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_RR_TRIES | src/mip/solver.rs:36794 | 2 | 1 ラウンドの乱択丸めの試行数 | M (analysis/objprobe_20261113.md) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_EVERY | src/mip/solver.rs:36812 | 1 | 目的の上限つきプロービングを何ラウンドおきに回すか | M (同上) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_TIME_FRAC | src/mip/solver.rs:36813 | 0.1 | そのプロービングの時間の合計の上限 (時間上限の割合) | M (同上) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_GAP | src/mip/solver.rs:36818 | 0.1 | 相対ギャップがこれ以下のときだけ回す | M (同上) | th | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_P_STREAK | src/mip/solver.rs:36824 | 3 | 固定の出ないラウンドがこの回数続いたらこのループでは止める | M (kasai の例) | stall | ○ | 同上。成果で止める形 (簡単な停滞の数え) |
| ENOMOTO_T_MIP_OBJPROBE_CALL_SECS | src/mip/solver.rs:36849 | 5.0 | 1 回のプロービングの時間の上限 (秒) | M (analysis/objprobe_20261113.md) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_GIVEUP | src/mip/solver.rs:36850 | 400 | 1 回の中でこの列数で固定 0 ならやめる | M (同上) | stall | ○ | 同上 |
| ENOMOTO_T_MIP_OBJPROBE_MAX_COLS | src/mip/solver.rs:36854 | 1000 | 1 回で試す列の上限 | M (同上) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_FJ_POOR_GAP | src/mip/solver.rs:41964 (fj_poor)、42954 (poll_find_thread) | 0.5 | 暫定解が FJ だけで根の LP との相対ギャップがこれを超えたら「質の悪い FJ の解」とみなす (解発見スレッド・裏の RENS を起こす / 止める) | M (40 問 + 16 問の計測、注の中。path なし) | th | ○ | 解発見スレッドの止めのしきい値 FIND_THREAD_STOP_GAP の既定もこの値。41813・41826 (POOR_NOINC・HEUR_ADAPT の試作) は除いた |
| ENOMOTO_T_MIP_TREE_RESTART_FIRST | src/mip/solver.rs:45230 | 1000 | 木の中の再スタートの判定を始める全体のノード数 | H (HighsMipSolver::run の写し) | th | ○ | TREEEFF `r` (既定) の mode 2。43813 (試作 OBJSHAVE) は除いた |
| ENOMOTO_T_MIP_TREE_RESTART_EVERY | src/mip/solver.rs:45239 | 100 | 判定の間隔 (ノード) | H | eff | ○ | 同上。43806 は除いた |
| tree_restart_due:0.05/r・20 | src/mip/solver.rs:45276 | 0.05・20 | 「木が大きい」: ギャップの縮み < 1 + 0.05/r かつ 見積もり ≥ 20 r × ノード数 | H | th | ○ | 裸の数 (HiGHS の写し) |
| tree_restart_due:10+0.0005n・1.5^k | src/mip/solver.rs:45286 | 10・0.0005・1.5 | 「木が大きい」がこの回数 r (10 + 0.0005 × ノード数) × 1.5^(再スタートの回数) 続いたら再スタート | H | stall | ○ | 裸の数 (HiGHS の写し)。TREEEFF `g` (既定) で前回の再スタートの得 σ で回数を割る (既に動的) |
| ENOMOTO_T_MIP_TREE_RESTART_MIN_LEFT | src/mip/solver.rs:45338 | 0.1 | 残り時間が時間上限のこの割合以上のときだけ木の中で再スタート | N | th | ○ | 21514 (試作 INC2 などの枝) は除いた |
| ENOMOTO_T_MIP_TREE_RESTART_GUARD_ROOT | src/mip/solver.rs:45413 | 1.0 | 根のやり直しの見込みの費用 = 木に入るまでの秒 × この倍率 | N | w | ○ | ガード `KR` (TREEEFF `r` の既定)。`R` の費用に入る |
| ENOMOTO_T_MIP_TREEEFF_FIX_FRAC | src/mip/solver.rs:45424 | 0.05 | ガード `K`: 新たな固定がこの割合未満で効くカットも少なければ止める | M (analysis/treeeff_20261111.md) | th | ○ | TREEEFF `r` |
| ENOMOTO_T_MIP_TREE_RESTART_MIN_FIX | src/mip/solver.rs:45425 | 1 | ガード `K` の固定の数の下限 (本) | M (analysis/tree_close1_20261104.md) | th | ? | 45327 (tree_restart_due の mode ≠ 2 の枝) は除いた |
| ENOMOTO_T_MIP_TREE_RESTART_GUARD_KFRAC | src/mip/solver.rs:45480 | 0.1 | ガード `K`: 効いているカットの行が問題の行のこの割合 (と KCUTS 50) 未満 | N | th | ○ | KCUTS (50) は候補表の外 (同じ行)。45469 (`k`) は既定の文字にない |
| ENOMOTO_T_MIP_TREE_RESTART_GUARD_RDQ | src/mip/solver.rs:45437 | 1e-3 | ガード `R`: 刈った重み q の伸びがこれ未満なら止まっているとみなす | M (eil33-2 の例、path なし) | th | ? | 数値の揺れを除く意味もある |
| ENOMOTO_T_MIP_TREE_RESTART_GUARD_CROWS | src/mip/solver.rs:45463 | 0.1 | presolve で落ちる見込みの行が問題の行のこの割合以上なら `R` を通す | N | th | ○ | 45476 (`C`) は既定の文字にない |
| ENOMOTO_T_MIP_TREE_RESTART_GUARD_COST | src/mip/solver.rs:45500 | 1.0 | ガード `R`: 木の残りの見込みが費用 × この倍率未満なら止める | N | w | ○ | TREEEFF `f` (既定) で費用 = 根のやり直し + r × 木の秒 / q。45472・45474 (`c`・`C`) は除いた |
| ENOMOTO_T_MIP_TREEEFF_CRATIO | src/mip/solver.rs:45505 | 0.3 | 効いているカットの行が問題の行のこの割合以上なら `R` で止めない | M (analysis/treef_20261209) | th | ○ | |
| ENOMOTO_T_MIP_UNB_FEAS_SECS | src/mip/solver.rs:45998 | 60.0 | 根の緩和が非有界のとき、実行可能性の問題に使う秒の上限 | N | safe | × | UNB_FEAS (既定) の道。まれな道 |

載せた: 85 行 (環境変数・const 77 行 + 裸の数 8 行。候補の行では 93 件で、同じ名前・役割の使い場所は 1 行にまとめた)。種類: eff 40・th 27・stall 12・w 5・safe 1。 対象: ○ 72・? 12・× 1。

### 除外した候補 (237 件のうち 144 件)

| 理由 | 件数 | 主なもの |
|---|---|---|
| 試作の枝 (`env_str!` の試作が条件、または env_def の既定の文字に無い文字の枝) | 84 | OBJSHAVE (try_fj・objshave_decide)、HEURGAP、HO1_LNSBANK、TREERENS、SMALL1、ROOTRACE、ROBUST_ROOTIPM、ROOTPAR_PH、INCUMB `a`、ROOTCAP `w`、TREE_RESTART_INC2 系 6、ROBUST_LNSFREQ 3、HEUR1T・HEUR_ADAPT (SUBFJ_A・GAP_A・TREE_A/B・adapt_tree_f の 3 件・23953/23962)、TIMEDEP `n` 2、FJSUB 2、ROBUST_TSTALL 4、ROBUST_STALL `w`、ROOT_LMIP 2、PARORD 4、TC `q`、SUBMIP_NOSOL_STOP 2、ORBITOPE_REASON 2、S4_TINYGAP、RESTART_FIRST_LPW 2、LOSE6_3 2、LOSE6_1 2、SUBCAP 3、POOR_NOINC 1、T1MIX 2、TICKS `j` の FJDET 4、PAR4ROLE `a` 2、HYBRID 2、TREEEFF `c`・`n` 2、TRNOFIX 4、TREE_PHYS_CAP、EARLY_RESTART_JOIN |
| 既定の道で別の値に置き換わる・判断に使われない | 33 | RESTART_FAC 4 件 (RSTLOOSE `t` で FIRST_FAC に置き換え)、EARLY_RESTART_FRAC 19843 (同じ)、FJ_NOSOL_FRAC 2 件 (ROOTFJ `k`・PRECHAIN `L` で 1.0)、RHEUR_POOL・RHEUR_CLOSE (RHBUDGET で共有の予算が切)、HEUR_TRIG_START/FRAC/STOP/DELTA (`mu` の形では使わない)、MU_MIN_OBS 26734 (FOCUS=auto だけ)、OBJPROBE の `h` の束 8 件、TREE_RESTART_MIN_FIX/FIX_FRAC 45327・45328・45424 (mode 2・TREEEFF `r` で別の値)、ガードの `k`・`l`・`c`・`C`・`g`・`q` の 8 件 (既定のガードは `KR`) |
| 切り替えの印 (env_def の文字そのもので数値でない) | 15 | EARLYHEUR・RHEUR・ROOTFJ・ROOTCAP 2・ROOTCAP_SMOOTH・SUBMIP_HALT・RENS_RESUME・ALNS_TREE0・FJ_NOSOL_EXTEND 2・SMALL2_FJSTOP・SUBMIP_NOSOL_CAP_SERIAL・HEUR_MU_ROLE_OBS・OBJPROBE (中の値は別に判定した。ROOTRESTART2 だけは指示により表に載せた) |
| 既定 0 で切 | 7 | ROOT_HEUR_TIME_FRAC 2 (0 で根のヒューリスティクスの時間の打ち切りが切)、ROOT_LNS_REPEAT・PATIENCE・TIME_FRAC (REPEAT 0 で切)、SUBWAIT・SUBWAIT_MIN (SUBWAIT 0 で切) |
| 他の分担 (木の中の対称性の伝播 = orbital fixing の上限、FVQq) | 4 | SYM_OF_ORBIT_MEM_MB・SYM_OF_SCHREIER_ORBIT・SYM_OF_SCHREIER_MEMO・SYM_OF_SCHREIER_GENS (どれも記憶の上限で、載せても safe ×) |
| 診断 | 1 | FJ_SEED (種をずらす診断、既定 0) |

### 気付いたこと (候補表の外)

- raw.tsv で solver.rs の分担 `?` の 332 件の中に、HNG2 の道の値が多く残っている (この表には入れていない): LMBOOST_RECENT・LMBOOST_MIN_SECS・LMBOOST_GAP・LMBOOST_FRAC・LMBOOST_STALL (42650、既定の LMBOOST の中)、
  LOCALMIP_TIME_FRAC (17774・42318、既定の FJ のスレッド・PRECHAIN の中、`.min(10.0)` の裸の数と組)、SUBMIP_OUTCOME_MIN_NODES (22177)、HEUR_TRIG_NODES (26686)、
  TREE_RESTART_GUARD_KCUTS (45480)、`ENOMOTO_MIP_S3GAP` (0.002、名前が `ENOMOTO_T_` でない)、RHBUDGET_PUMP_Q・DIVE_Q (SCIP の maxlpiterquot の写し、20100・20121)。
- 注と値の食い違い: SUBMIP_NOSOL_CAP (注「既定 0」、値 250)、ROOT_OBJ_PROBE_PASSES (注「既定 1」、値 3)、OBJPROBE (注「既定では使わない」、env_def で `rpc` が既定)。

## B. 前処理・プロービング・LCG の前処理の回・対称性

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_T_MIP_CLQ_MAX_ROW_LITS (const MAX_ROW_LITS) | src/mip/clique.rs:67・70・311 | 2000 | クリーク表 (CLQTAB、既定) で、1 行のクリークを旧来の文字ごとの隣接に展開する (互換) 行の文字数の上限 | N | eff | ? | CLQTAB の中では互換の展開の範囲だけを決める (行の衝突は落とさない) |
| ENOMOTO_T_MIP_CLQ_MAX_ROW_EDGES (const MAX_ROW_EDGES) | src/mip/clique.rs:69・73・311 | 20_000 | 同じく展開する行の辺 (組) の数の上限 | N | eff | ? | 同上 |
| ENOMOTO_T_MIP_SYM_TIME | src/mip/mod.rs:6892、src/mip/compsplit.rs:246 | 0.3 秒 | 対称性の検出の時間の上限 (前処理の終わり) | M (nw04 の生成元の数と速さ、mod.rs:6898 の注; analysis/beasleyC3_r3_20261020.md) | safe | ? | 主の検出では ×SAFE (3 秒) の安全網で、打ち切りは下の手間。成分分解の同型の検出 (compsplit.rs:246) は ×SAFE なしの素の 0.3 秒で効く (壁時計、1T の決定性に響く) |
| ENOMOTO_T_MIP_PRESOLVE_WORK_SYM | src/mip/mod.rs:6904 | 2.5e7 | 対称性の検出の手間 (細分化で読んだ非零) の上限 | M (計測 21 で PRESOLVE_WORK を既定化、mod.rs:11568) | eff | ○ | 生成元の数が変わると根のカットの道が変わる (nw04: 1 個 7〜8 秒・3 個 12.5〜13.4 秒) |
| ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG | src/mip/mod.rs:6904 | 1.3e8 | 同じく細分化の並べ替えを L(1+log2 L) で数えた手間の上限 | M (nw04、mod.rs:6899 の注) | eff | ○ | |
| ENOMOTO_T_MIP_SYM_TRIES | src/mip/mod.rs:7012 | 2000 | 対称性の検出で試す組の回数の上限 | N | stall | ○ | |
| ENOMOTO_T_MIP_SYM_TWIN_GENS | src/mip/mod.rs:7144 | 500 | 双子の組から足す入れ替え (生成元) の数の上限 | N | eff | ○ | 同じ式に裸の数 `2e7 / n` (記憶の上限、safe ×) |
| ENOMOTO_T_MIP_SYM_PPLEX_NEW | src/mip/mod.rs:7294 | 100 | 詰め込みオービトープ (SYM_PPLEX、既定) のために集める新しい置換の数の上限 | N (機能は analysis/scipsym_20261120、SCIP 由来) | eff | ○ | |
| ENOMOTO_T_MIP_SYM_PPLEX_WORK | src/mip/mod.rs:7295 | 5e7 | 同じく手間の上限 | N | eff | ○ | |
| ENOMOTO_T_MIP_SYM_SST_GENS | src/mip/mod.rs:7329 | 64 | SST のカットで使う固定群の生成元の数の上限 | N | eff | ○ | 目的が全部 0 の問題だけ (SYM_SST_FEAS、既定) |
| ENOMOTO_T_MIP_SYM_SST_WORK | src/mip/mod.rs:7330 | 5e7 | SST の置換の合成の手間の上限 | N | eff | ○ | 同上 |
| ENOMOTO_T_MIP_ORBGRP_MEM | src/mip/symmetry.rs:2459 | 1e7 | 群の構造からオービトープを作るときの s·s·n の記憶の上限 | N | safe | × | ORBGRP は既定で入 |
| ENOMOTO_T_MIP_HO6_SYMREFINE_ITERS | src/mip/symmetry.rs:163 | 100000 | 色の細分化の回数の上限 (実質は不動点まで) | N | safe | × | |
| ENOMOTO_T_MIP_SYMPRE_PROBE_FRAC | src/mip/symmetry.rs:1260 | 0.5 | 浅い探り (SYMPRE の (3)) に回す残りの時間・手間の割合 | M (analysis/sassy_20261110.md: cod105・mushroom-best) | eff | ○ | sympre.rs:58 の注は「試作」だが env_def の既定が `probe` で既定で通る (要確認、?) |
| ENOMOTO_T_MIP_ORBPP_REPROBE_ROUNDS | src/mip/mod.rs:9738 | 5 | 静的オービトープの固定の後の伝播・固定・プロービングの繰り返しの回数の上限 | N (機能は analysis/scipslow_20261119) | stall | ○ | 静的なオービトープで固定が出たときだけ |
| ENOMOTO_T_MIP_ORBPP_REPROBE_WORK | src/mip/mod.rs:9740 | 200 × 非零 | 同じくプロービングの手間の上限 | N | eff | ○ | 同上 |
| ENOMOTO_T_MIP_CLIQUE_EXTEND_MAX | src/mip/mod.rs:8000 | 1000 | クリーク行の拡張で 1 行に足す文字の数の上限 | N | eff | ○ | サブ MIP では拡張しない。全体の上限は CLQEXT_CAP (HiGHS の maxNewEntries) |
| ENOMOTO_T_MIP_HNFPRE_WORK | src/mip/hnf.rs:574・774 | 3e8 | 整数等式の Hermite 標準形の消去の手間の上限 | N | eff | ○ | |
| ENOMOTO_T_MIP_HNFPRE_SECS | src/mip/hnf.rs:576・775 | 1.0 秒 | 同じく時間の上限 (手間と早い方で諦める) | N | eff | ? | 壁時計で、×SAFE なし (1T の決定性に響く) |
| hnf_presolve:3 | src/mip/mod.rs:8745 | 3 | HNF で境界を締めて前処理をかけ直す回の上限 | N | stall | ○ | 同じ行に裸の数 hnf.rs:773 `gcols.len() > 200_000` (大きさの上限、safe ×) |
| ENOMOTO_T_MIP_LIFTSPP_ROWLEN | src/mip/liftspp.rs:146 | 64 | 集合詰めで持ち上げる行の長さの上限 | N (形の絞りは analysis/typegap_20261214 の候補 A) | th | ○ | |
| ENOMOTO_T_MIP_LIFTSPP_GROW | src/mip/liftspp.rs:147 | 1.0 | 持ち上げで足す非零の予算 (元の非零の何倍か) | N | eff | ○ | |
| ENOMOTO_T_MIP_FEAS_FJ_EARLY_FRAC | src/mip/mod.rs:4049 | 0.1 | 前処理の中の早めの FJ2/Local-MIP の時間の上限 (時間の上限の割合) | N | eff | ○ | 時間の上限がないときは裸の数 `10.0` 秒 (同じ行)。壁時計 |
| ENOMOTO_T_MIP_FEAS_EARLY_LMIP_THREADS | src/mip/mod.rs:5781 | (threads/4).max(1) | 早めの探索で Local-MIP に回すスレッドの数 | M (fhnw-binpack4-4、mod.rs:5776 の注) | eff | ○ | 4T だけ (1T は交互)。1T と 4T で探索の配分が違うことが注に記録されている |
| ENOMOTO_T_MIP_FEAS_EARLY_LMIP_SLICE | src/mip/mod.rs:5810 | 0.2 | Local-MIP の 1 切れの長さ | N | eff | ○ | |
| ENOMOTO_T_MIP_DOMCOL_MIN_FRAC | src/mip/mod.rs:9614・9011 | 0.1 | 支配された 0-1 列の固定を採る下限 (自由な列の割合) | M (analysis/vsscip_slow_20261118/tree2/README.md 4 節: nw04 3.9%・rail507 58%) | th | ○ | サブ MIP では使わない |
| ENOMOTO_T_MIP_DOMCOL_REPRESOLVE_FRAC | src/mip/mod.rs:9647 | 0.05 | 支配の固定の後に前処理をかけ直す下限 (自由な列の割合) | N | th | ○ | |
| ENOMOTO_T_MIP_PROBE_EQUIV_ROUNDS | src/mip/mod.rs:10508 | 2 | プロービングの同値な組を代入して前処理をかけ直す回の上限 | N | stall | ○ | |
| ENOMOTO_T_MIP_PRR_MIN_FIXED | src/mip/mod.rs:10678・10658 | 1 | プロービングの後に前処理をかけ直す、固定の本数の下限 | M (drayage-25-23、mod.rs:10674 の注) | th | ○ | 締め付けのかけ直し (PRR_TIGHT=o・ENUM_ADAPT=1stz、既定) の判定にも使う |
| ENOMOTO_T_MIP_PROBE_REPRESOLVE_MAX | src/mip/mod.rs:10680 | 2 | プロービングの後のかけ直しの回の上限 | N | stall | ○ | 締め付けのかけ直し (tight) のときは上限なし |
| ENOMOTO_T_MIP_PRR_MIN_ROW_FRAC | src/mip/mod.rs:10747 | 0.1 | かけ直しの結果を採る、行の減りの割合の下限 | M (analysis/prr_harm_20261106.md: drayage 2.7%、momentum1 38〜43%) | th | ○ | |
| ENOMOTO_T_MIP_PROBE_EDGE_CAP_MULT | src/mip/mod.rs:13520・11579 | 10 × 非零 + 1 万 | プロービングで集める含意の組の本数の上限 (含意を使わない形) | N | eff | ○ | CLQPRB (既定) では主の求解の probe はもう一方を使う。この値はサブ MIP と LCG の probe_sweep の成果前の上限で効く |
| ENOMOTO_T_MIP_CLQPRB_EDGE_MULT | src/mip/mod.rs:13518・11580 | 40 × 非零 | CLQPRB の含意の組の本数の上限 (倍率) | N | eff | ○ | 下限は裸の数 `10 * nnz`、+1 万 |
| ENOMOTO_T_MIP_CLQPRB_EDGE_MAX | src/mip/mod.rs:13518・11580 | 6_000_000 | 同じく本数の上限 (絶対値) | N | safe | ? | 記憶の上限の色が濃い |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_ROW | src/mip/mod.rs:13650・11589・11936 | 2.5 | プロービングの手間の時計の重み (行の走査) | M (15 問の CPU 時間への回帰、analysis/presolve_work/fitprobe.py) | w | ? | 手間の時計の目盛り (ナノ秒相当)。成果で動かす値ではなさそう |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_ACT | src/mip/mod.rs:13651・11590・11937 | 5.0 | 同じく (活動量の更新) | M (同上) | w | ? | 同上 |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_CHG | src/mip/mod.rs:13652・11591・11938 | 68.0 | 同じく (境界の変更) | M (同上) | w | ? | 同上 |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_W_IMPL | src/mip/mod.rs:13653・11592 | 190.0 | 同じく (含意 1 本) | M (同上) | w | ? | 同上 |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE0 | src/mip/mod.rs:13630・11595 | 1.15e9 | プロービングで何も固定・締め付けられない間の手間の上限 | M (計測 21) | stall | ○ | 成果連動 (成果が出れば下の上限へ) の仕組みの中。LCG の probe_sweep も同じ値 |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE | src/mip/mod.rs:13630・11595 | 3.0e9 | 成果が出た後のプロービングの手間の上限 | M (計測 21) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_PRESOLVE_WORK_PROBE_SUB | src/mip/mod.rs:13632 | 5.0e8 | サブ MIP のプロービングの手間の上限 | N | eff | ○ | サブ MIP だけ |
| ENOMOTO_T_MIP_PROBE_WORK | src/mip/mod.rs:13401 | 20 × 非零 + 10 万 | 旧来のプロービングの手間 (行の走査) の上限 | M (30n20b8・neos-860300、mod.rs:13396 の注) | eff | ○ | サブ MIP だけ (成果連動はサブ MIP で使わない) |
| ENOMOTO_T_MIP_PROBE_TIME | src/mip/mod.rs:13402 | 0.5 秒 | 旧来のプロービングの時間の上限 | 同上 | safe | × | サブ MIP だけ、×SAFE |
| ENOMOTO_T_MIP_PROBE_TIME_FOUND | src/mip/mod.rs:13403 | 0.5 秒 | 同じく固定が出た後の時間の上限 | 同上 | safe | × | 同上 |
| ENOMOTO_T_MIP_PROBE_ADAPT_WORK | src/mip/mod.rs:13622 | 2000 × 非零 + 10 万 | 成果連動のプロービングの手間 (行の走査) の安全網 | M (HiGHS の runProbing にならう、40 問の計測 mod.rs:13600 の注) | safe | ? | 主の打ち切りは上の PRESOLVE_WORK_PROBE0/PROBE |
| ENOMOTO_T_MIP_CLQPRB_TIME | src/mip/mod.rs:13614 | 6.0 秒 | CLQPRB の時間の上限 | H (HiGHS は mzzv11 に 30 秒、注) | safe | × | ×SAFE |
| ENOMOTO_T_MIP_PROBE_ADAPT_TIME | src/mip/mod.rs:13616 | 3.0 秒 | 成果連動のプロービングの時間の上限 (CLQPRB でないとき) | M (40 問・300 秒・4 回) | safe | × | ×SAFE。CLQPRB の `g` の最初の試し (含意なし) で通る |
| ENOMOTO_T_MIP_PROBE_ADAPT_TIME0 | src/mip/mod.rs:13621 | 1.0 秒 | 何も得られない間の時間の上限 | M (air03 0.9→4.0 秒・nw04、注) | safe | × | ×SAFE。手間側は PROBE0 |
| ENOMOTO_T_MIP_CLQPRB_BASE_MULT | src/mip/mod.rs:13667・11599 | 2.0 | プロービングの回数の予算の初期値 (候補の数の倍率) | N | eff | ○ | 成果連動の予算の中 (成果で伸びる) |
| ENOMOTO_T_MIP_PROBE_PASSES | src/mip/mod.rs:13669・11600 | 10 | プロービングの巡の上限 | H (HiGHS は前処理のループで繰り返す、注) | stall | ○ | 次の巡に入る条件は裸の数 probe:0.01 (下の行) |
| probe:0.01 | src/mip/mod.rs:14243 | 0.01 | 1 巡の固定が候補のこの割合以上なら次の巡へ | N | th | ○ | |
| ENOMOTO_T_MIP_PRESOLVE_WORK_SAFE | src/mip/mod.rs:11605 | 10 | 手間で打ち切るときの時間の上限の安全網の倍率 | N | safe | × | |
| ENOMOTO_T_MIP_CLQPRB_G_MIN | src/mip/mod.rs:13448 | 1 | CLQPRB の `g` (既定): 含意なしの試しの成果がこの数以上のときだけ含意ありでやり直す | N | th | × | 段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_CLQPRB_S_RHO | src/mip/mod.rs:13492 | 2.0 | CLQPRB の `s` (既定): 含意ありと含意なしの成果の比がこれ未満なら含意なしに戻す | M (puriri ρ 1.77、mod.rs:13483 の注; analysis/gate2_20261117/clqprb_s) | th | × | 段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_BLOCKS | src/mip/mod.rs:13736・14316 | 4 | プロービングの先読みの窓の塊の数 | N | eff | × | PREPAR (`ple`、既定) の窓。par_threads >= 1 なので 1T でも窓を作る形 (要確認)。結果はスレッドの速さによらない。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_BSZ | src/mip/mod.rs:13738 | 8 | 窓の塊の大きさの初期値 | N | eff | × | 同上。下限は裸の数 2。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_BSZ_MAX | src/mip/mod.rs:13737 | 32 | 窓の塊の大きさの上限 | N | eff | × | 同上。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_CLONE_MULT | src/mip/mod.rs:13746・13891 | 0.25 | 塊の手間を定義域の写しの手間の何倍以上にするか | M (neos-4722843-widden、注) | eff | × | 同じ式に裸の数 `16` (写し 1 要素の手間の重み、w)。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_BSZ_WORK_MAX | src/mip/mod.rs:13891 | 64 | 手間から決める塊の大きさの上限 | N | eff | × | 同上。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| probe:32 | src/mip/mod.rs:13744・13872・13877 | 32 (倍々で 1024 まで) | 固定が続くときに逐次に試す候補の数 | N | eff | × | PREPAR の窓の中。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_EQ_BSZ | src/mip/mod.rs:14316 | 32 | 同値な組の巡 (PREPAR の `e`、既定) の塊の大きさ | N | eff | × | サブ MIP のスレッドでは使わない。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PROBE_EQUIV2_TIME | src/mip/mod.rs:14292 | 0.5 秒 | 同値な組の巡の時間の上限 | M (nw04・air03・neos-960392、注) | safe | × | ×SAFE |
| ENOMOTO_T_MIP_PROBE_EQUIV2_GIVEUP_TIME | src/mip/mod.rs:14293 | 0.1 秒 | 1 組も見つからなければやめる時間 | 同上 | safe | × | ×SAFE |
| ENOMOTO_T_MIP_PRESOLVE_WORK_EQUIV2 | src/mip/mod.rs:14296 | 5.0e7 | 同値な組の巡の手間 (行の走査) の上限 | N | eff | × | 諦める手間は裸の数 `w / 5`。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_EQUIV2_PWORK_CAP | src/mip/mod.rs:14306 | 5.0e8 | 同値な組の巡の手間 (pwork の重み) の上限 | M (analysis/equiv2pw_20261119: mzzv42z) | eff | × | 段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_EQUIV2_PWORK_GIVEUP | src/mip/mod.rs:14306 | 1.0e8 | 1 組も見つからなければやめる手間 | M (同上) | stall | × | 段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PROBE_EQUIV2_MIN_FRAC | src/mip/mod.rs:14404 | 0.05 | 見つけた組を使う下限 (候補の割合) | M (計測 23 で既定化、mod.rs:13673) | th | × | atlanta-ip は 5% 未満で捨てていた (CP-SAT は全部使う、mod.rs:14400 の注)。段 2 で訂正: 主の求解では PRELCG `P` が置き換え、サブ MIP では切れる (既定の道を通らない) |
| ENOMOTO_T_MIP_PROBE_EARLY_CANDS | src/mip/mod.rs:14830 | 64 | 早めの短いプロービングで試す 0-1 列の数 | N | eff | ○ | サブ MIP では使わない |
| ENOMOTO_T_MIP_PROBE_EARLY_FRAC | src/mip/mod.rs:14901 | 0.1 | 早めのプロービングの固定を採ってかけ直す下限 (自由な列の割合) | N | th | ○ | |
| ENOMOTO_T_FOLD_MAX_RATIO | src/simplex/lp_fold.rs:1370 (src/mip/fold.rs:106 から) | 0.95 | 畳み (FOLD、既定 `rinq`) を使う縮みの割合の上限 | N | th | ○ | |
| ENOMOTO_T_LARGE_PRESOLVE_MIN_ROWS (const LARGE_PRESOLVE_MIN_ROWS) | src/presolve.rs:587、src/params.rs:1069 | 10_000 行 | 大きな問題向けの設定 (不等式行の列シングルトン) を使う行数の下限 | M (Netlib の A/B、analysis/seba_presolve_20260923.md、params.rs の注) | th | ○ | LP と MIP の共通の前処理。不動点モード (既定) では列シングルトンの判定だけ |
| ENOMOTO_T_PRESOLVE_WORK_BUDGET (const PRESOLVE_WORK_BUDGET) | src/presolve.rs:602、src/params.rs:1063 | 200 × 大きさ | 不動点モードの前処理の作業量 (読んだ非零) の予算 | N | eff | ○ | LP と MIP の共通 |
| ENOMOTO_T_FIXPOINT_RELTOL (const FIXPOINT_RELTOL) | src/presolve.rs:1476、src/params.rs:1104 | 1e-3 | 外側の回の不動点の判定で境界の変化を進展とみなす相対の閾値 | N | th | ? | 数値の許容誤差に近いが意味は停滞の判定。616・773 の使い場所は既定で通らない (除外に数えた) |
| ENOMOTO_T_EQPROP_ROUNDS (const EQPROP_ROUNDS) | src/presolve.rs:767、src/params.rs:985 | 2 | 等式行の伝播を行う外側の回の数 | N | stall | ○ | LP と MIP の共通 |
| ENOMOTO_T_DOUBLETON_STRIKES (const DOUBLETON_STRIKES) | src/presolve.rs:1088、src/params.rs:1083 | 1 | doubleton がこの回数続けて何も消さなければ止める | N | stall | ○ | 同上 |
| ENOMOTO_T_PARALLELCOLS_STRIKES (const PARALLELCOLS_STRIKES) | src/presolve.rs:1373、src/params.rs:1087 | 2 | parallelcols がこの回数続けて何も併合しなければ止める | N | stall | ○ | 同上 |
| ENOMOTO_T_EMPTY_ROW_FEAS_TOL (const EMPTY_ROW_FEAS_TOL) | src/presolve/foldfixed.rs:45、src/params.rs:913 | 1e-7 | 空行の残差を実行不能とみなす下限 | H (HPresolve の primal_feasibility_tolerance、analysis/wrong3470_20261114.md) | tol | × | |
| ENOMOTO_T_MIP_G5SEQ_C (補足) | src/mip/mod.rs:2304 | 0.5 × (行+列)、下限 100 | 最後の研磨の LP (POLISH_IPM=`i`・POLISH_PRESOLVE=1、既定) の単体法の反復の上限 | N | eff | ○ | c2 の候補にはなく、env_def の枝の中で見つけた。raw.tsv 405 行 (分担 `?`)。ほかの表と重なれば消す |

### 除外した件数 (c2 の 228 件)

載せたのは 94 件で、名前でまとめて上の表の行にした (表は裸の数・補足を含めて 78 行)。除外は 134 件。

| 理由 | 件数 | 例 |
|---|---|---|
| `env_def!` の入切の印そのもの (数の値でない。枝の中の値は上の表に載せた) | 61 | CLQTAB・COMPSPLIT・FOLD・LIFTSPP・PRELCG・SYMFAST・DOMCOL など |
| 試作 (`env_str!` で入れる枝、値の文字が既定に含まれない枝の中だけ) | 37 | fold の `A`・`N` (STAGE2_MIN・STAGES)、genlazy の全部 (GEN_LAZY 試作)、hnflat・hnfsubst、PRELCG `F`・SYMKEEP の検出、SUBB_SYM・HO6_SYMRESTART、SYM_UNION (SYM_OF_ORBIT_MEM_MB・SCHREIER_GENS)、SYMREFL、CLQEXT_KNAP、ORDINV の `q`、FINCLEAN、PRB_TABLE、PROBE_ADAPTIVE_SUBMIP、CLQPRB の `n`、ROWFOLD、HO3_SYMBT、SYMPRE の `d1` |
| 既定 0・上限なし・効かない値 (その機能・判定が既定で切) | 14 | PROBE_EACH・PROBE_BASE・PROBE_USELESS_MAX・SYM_TIME_EXT (と EXT_RATE・EXT_MIN_GENS)・ORBGRP_KTRY・HNFPRE_REPRE_MIN (1 = 今まで通り)・PROPAGATION_FIXPOINT・EQPROP_FIXPOINT・EQPROP_SKIP_IDLE・FORCING_COL・DUALPROPAGATE (と STRIKES) |
| 診断 (道筋を変えない) | 8 | SYMREFL_PRE_TIME (SYMREFL_PRE_DIAG)、ROWSYMH の `d`、sympre0::diag |
| 入切・方式の印の const (数の値でない) | 8 | PRESOLVE_REL_TOL・REDEQ_MODE・PRESOLVE_FIXPOINT・INEQ_SINGLETON_LARGE・PRESOLVE_SPLIT_G・OPPOSITE_PAIR_EQUALITY・AGG_PIVOT_UNSCALED・ROUND_STRUCT_STOP |
| 既定のモードでは通らない枝 (従来モードだけ・ORDINV `e` だけ) | 4 | PRESOLVE_EXTRA_ROUNDS_LARGE・PROPAGATION_PASSES_LARGE・FIXPOINT_RELTOL の 616・773 行 |
| 乱数の種 | 2 | FEAS_FJ_EARLY_SEED (5688・5811) |

## C. 解探し・サブ MIP・FJ・Local-MIP・ALNS・PRECHAIN

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_T_MIP_SUBMIP_TIME_FRAC | src/mip/solver.rs:9701 (使う所 heuristics.rs:2131) | 0.07 | サブ MIP の時間の上限 = 残り時間 × この割合 | M (analysis/10teams_20261023.md) | eff | ○ | 外側の最初の根は SUBMIP_HIGHS の t で置き換わる。木の大近傍探索では予算 (LNS_CALL_MIN など) でさらに頭打ち。RENS・RRC などが一時的に書き換える |
| ENOMOTO_T_MIP_SUBMIP_TIME_MAX | src/mip/solver.rs:9702 (使う所 heuristics.rs:2131) | 6.0 | 同じ上限の最大の秒 | M (analysis/10teams_20261023.md) | eff | ○ | 同上 |
| ENOMOTO_T_MIP_SUBMIP_HIGHS_TIME_FRAC | src/mip/heuristics.rs:2133 | 1.0 | 外側の根のサブ MIP の時間の上限 = 残り時間 × この割合 (ノード数で止める前提) | H (solveSubMip は残り時間を渡す) | eff | ○ | 外側の最初の根だけ (サブ MIP の中・木・再スタート後の根は 0.07・6 秒の式) |
| ENOMOTO_T_MIP_SUBMIP_HIGHS_TIME_MAX | src/mip/heuristics.rs:2133 | ∞ | 同じ上限の最大の秒 (上限なし) | H | eff | ? | 上限なし = 実質は使っていない |
| solve_submip:500 | src/mip/heuristics.rs:4072・4181・4647、heur_scip.rs:101・324 ほか | 500 | サブ MIP のノード上限 (RINS・根の被約費用・Crossover・Proximity・locks 系など、呼ぶ側の裸の数) | N (heur_subfix.rs:12 の注で HiGHS は 200 + ノード数/20 と別) | eff | ○ | 下の NODES_MULT 系の倍率がかかる。成果連動の打ち切り (ROOT_SUBMIP_CTL) は別 |
| ENOMOTO_T_MIP_SUBMIP_NODES_MULT | src/mip/heuristics.rs:2586 | 1.0 | サブ MIP のノード上限の倍率 (全部) | M (analysis/submip_nodes_20261101.md) | eff | ○ | 倍率の口 (1.0) |
| ENOMOTO_T_MIP_SUBMIP_NODES_MULT_{ROOT,TREE,DEEP} | src/mip/heuristics.rs:2587-2591 | 1.0・1.0・1.0 | 外側の根・外側の木・入れ子のサブ MIP 別のノード上限の倍率 | M (analysis/submip_nodes_20261101.md) | eff | ○ | DEEP はサブ MIP の中だけ。倍率の口 (1.0) |
| ENOMOTO_MIP_RENS_MAX_DEPTH | src/mip/heuristics.rs:3129 | 2 | RENS のサブ MIP の入れ子の深さの上限 (深さ 3 の RENS を作らない) | M (analysis/submip_where_20261101.md・rens_depth3_20261101.md) | eff | ○ | tunable! だが名前が ENOMOTO_MIP_。サブ MIP の中で効く |
| ENOMOTO_T_MIP_SUBMIP_RENS_DEPTH | src/mip/heuristics.rs:3045 | 2 | 暫定解なしの入れ子の RENS を許す深さ (SUBMIP_HIGHS の h で既定の道) | M (注: 30n20b8 の最初の解は深さ 3) | eff | ○ | サブ MIP の中だけ。RENS_MAX_DEPTH と重なる (実効は小さい方) |
| ENOMOTO_T_MIP_SUBMIP_RENS_OLD_FRAC | src/mip/heuristics.rs:3168 | 0.3 | 深さ 1 のサブ MIP (打ち切り値あり) の中の旧来の RENS に渡す残り時間の割合 | M (注: 0.07 では 0.5 秒で時間切れ) | eff | ○ | サブ MIP の中だけ (submip_rens_old が SUBMIP_HIGHS の h で真) |
| ENOMOTO_T_MIP_NOINC_SUBMIP_FRAC | src/mip/heuristics.rs:3222 | 0.4 | 暫定解なしの根の RENS (ダイビング式) のサブ MIP の時間の割合 | M (注: neos-1456979・40 問) | eff | ? | 外側の最初の根は SUBMIP_HIGHS の t で置き換わり効かない。効くのは再スタート後の根 (打ち切り値なし・fj_poor のとき) |
| ENOMOTO_T_MIP_NOINC_SUBMIP_MAX | src/mip/heuristics.rs:3223 | 20.0 | 同じサブ MIP の時間の最大の秒 | M (同上) | eff | ? | 同上 |
| ENOMOTO_T_MIP_NOINC_RENS_NODES_MULT | src/mip/heuristics.rs:3226 | 1.0 | 同じサブ MIP のノード上限 (500) の倍率 | N | eff | ○ | 倍率の口 (1.0)。外側の根ではこれと 500 が実際の止め |
| ENOMOTO_T_MIP_NOINC_RENS_RATE | src/mip/heuristics.rs:3232 | 0.8 | 暫定解なしの根の RENS の目標の固定率 | M (注: neos-1456979・timtab1) | eff | ○ | 外側の根 |
| ENOMOTO_T_MIP_NOINC_RENS_TRIES | src/mip/heuristics.rs:3233 | 1 | 同じ RENS のやり直しの回数 (1 = やり直さない) | M (注: 30n20b8 で 0.8→0.4→0.2 が進まず) | stall | ○ | 外側の根 |
| ENOMOTO_T_MIP_SUBMIP_RENS_RATE | src/mip/heuristics.rs:3249 | 0.6 | サブ MIP の中の RENS の目標の固定率の初め | H (HiGHS の RENS の 0.6) | eff | ○ | サブ MIP の中だけ |
| ENOMOTO_T_MIP_SUBMIP_RENS_TRIES | src/mip/heuristics.rs:3250 | 4 | サブ MIP の中の RENS のやり直しの回数 | M (注: 30n20b8、HiGHS の深さ 1 は 0〜1 ノード) | stall | ○ | サブ MIP の中だけ |
| ENOMOTO_T_MIP_SUBMIP_RENS_NODES_MULT | src/mip/heuristics.rs:3251 | 0.1 | サブ MIP の中の RENS のノード上限の倍率 (500 × 0.1 = 50) | M (30n20b8 の注、analysis/noinc_20261222/README.md 4.3・5.2 節) | eff | ○ | サブ MIP の中だけ。cmflsp50 で効いているのはこの値 (4.3 節) |
| ENOMOTO_T_MIP_SUBMIP_RENS_TIME_FRAC | src/mip/heuristics.rs:3252 | 0.15 | サブ MIP の中の RENS の時間 = 親の残りの割合 | M (同上) | eff | ○ | サブ MIP の中だけ |
| ENOMOTO_T_MIP_SUBMIP_RENS_TIME_MAX | src/mip/heuristics.rs:3253 | 3.0 | 同じ時間の最大の秒 | M (同上) | eff | ○ | サブ MIP の中だけ |
| rens_hs:0.5・0.1 | src/mip/heuristics.rs:3280-3282 | 0.5・0.1 | RENS のやり直しの目標 = 達した固定率 × 0.5、0.1 未満ならやめる | H (HiGHS の RENS) | th | ○ | サブ MIP の中 (TRIES 4) で効く。外側は TRIES 1 で通らない |
| ENOMOTO_T_MIP_RENS_RATE | src/mip/heuristics.rs:3742 | 0.6 | サブ MIP の近傍の目標の固定率の初め (determineTargetFixingRate)。0.9・1.1 倍の幅、0.05〜0.95 で切る | H | eff | ○ | 既に動的 (成功・実行不能だった固定率の平均で幅を動かす) |
| ENOMOTO_T_MIP_SUBFIX_RATE0 | src/mip/heur_subfix.rs:103 | 0.6 | SUBFIX (既定 rtcqf) のダイブの目標の固定率の初め (全スレッド共通の記録) | H | eff | ○ | 既に動的 (RENS_RATE と同じ式)。外側の根の RENS (暫定解あり)・木の RINS |
| subfix_dive_with:0.1 | src/mip/heur_subfix.rs:209 | 0.1 | ダイブの 1 段で固定を進める幅 (残りの自由な列の 1 割) | H (heur_subfix.rs 冒頭の注) | eff | ○ | 失敗で幅を半分にする (段の中は動的) |
| ENOMOTO_T_MIP_SUBFIX_ITERS_MULT | src/mip/heur_subfix.rs:202 | 20.0 (+ 1 万) | ダイブの LP 反復の上限 = ノードの平均反復 × 20 + 10000 | N | eff | ○ | |
| ENOMOTO_T_MIP_SUBFIX_TRIES | src/mip/heur_subfix.rs:203 | 5 | 根で実行不能のときのやり直しの回数 | N | stall | ○ | |
| ENOMOTO_T_MIP_SUBFIX_RETRY_MIN | src/mip/heur_subfix.rs:438 | 0.2 | やり直しの目標 (達した固定率 × 0.5) がこれ未満ならやり直さない (`q`) | M (注: momentum1 cand1107) | th | ○ | |
| ENOMOTO_MIP_S4_RINSRATE | src/mip/heuristics.rs:4169、heur_subfix.rs:385 | 0.5 | 外側の根の RINS は固定率がこれ未満ならサブ MIP にしない (env_def の既定の文字) | M (analysis/highs_slow_20261106/S4.md、cod105) | th | ○ | 外側の根だけ |
| rins_highs:0.1 | src/mip/heuristics.rs:4163 | 0.1 | RINS (HiGHS の形) の固定率が 0.1 未満ならサブ MIP にしない | H | th | ○ | |
| ENOMOTO_T_MIP_RINS_FILL_MIN | src/mip/heuristics.rs:4035 (と 4034 の 0.5) | 0.2 (・0.5) | 旧来の RINS で、一致する列が整数列の 5 割に届かなければ 5 割まで足す。2 割未満なら諦める | H (heuristicNeighbourhood に倣う) | th | ? | 既定では SUBMIP_HIGHS の i で rins_highs に行くので、通るのは再スタート後の根だけ (TRIM r で i が抜ける) |
| ENOMOTO_T_MIP_RHBUDGET_DIVE_Q | src/mip/heur_scip.rs:257 | 0.05 | locks・clique・vbounds の LP 1 回の反復の上限 = 求解の LP 反復 × 0.05 + OFS | S (maxlpiterquot の形) | eff | ○ | 根のダイビングと共通の RHBUDGET の規則 |
| ENOMOTO_T_MIP_RHBUDGET_OFS | src/mip/heur_scip.rs:257 | 1000 | 同じ上限の定数の項 | S | eff | ○ | 同上 |
| locks_heur:0.65・0.3 | src/mip/heur_scip.rs:330・369 (clique・vbounds は 407・444 で 1.0・0.3) | 0.65・0.3 | locks の固定を止める固定率と、サブ MIP にする最低の固定率 | S (heur_locks) | th | ○ | 外側の根だけ |
| scip_heur_ok:0.01 | src/mip/solver.rs:20162 | 0.01 | locks・clique・vbounds は暫定解がないか根の LP との差が 1% 以上のときだけ | N | th | ○ | 外側の根 |
| ENOMOTO_T_MIP_LPFACE_RATE | src/mip/heur_scip.rs:566 | 0.3 | LP face は固定できた整数列が 3 割未満なら使わない | S? (heur_lpface に倣う、値の根拠の記録なし) | th | ○ | 外側の根 |
| ENOMOTO_T_MIP_RRC_RATE | src/mip/heuristics.rs:4600 | 0.5 | 根の被約費用のサブ MIP: 固定率がこれに達したら固定を止める | H (rootReducedCost) | eff | ○ | |
| ENOMOTO_T_MIP_RRC_MIN_RATE | src/mip/heuristics.rs:4627 | 0.3 | 同じ: 固定率がこれ未満なら何もしない | H | th | ○ | |
| root_reduced_cost_inner:10 | src/mip/heuristics.rs:4591 | 1/10 | lurking bound が整数列の 1 割未満なら使わない | H | th | ○ | |
| ENOMOTO_MIP_P2RRC | src/mip/heuristics.rs:4634 | 0.9 | 伝播の後に自由な列の割合がこれ以上ならサブ MIP にしない (env_def の既定の文字) | M (analysis/par4slow_20261119/README.md、分布の空きに置いた値) | th | ○ | |
| ENOMOTO_T_MIP_RRC_TIME_FRAC | src/mip/heuristics.rs:4642 | 0.07 | 根の被約費用のサブ MIP の時間の割合 | M (注: 3% では 10teams で解の前に止まる) | eff | ? | 外側の最初の根は SUBMIP_HIGHS の t で置き換わり効かない (再スタート後の根で効く) |
| work_cap:20×非零+1e6 | src/mip/heuristics.rs:376・4599、heur_shift.rs:275 ほか | 20・1e6 | 伝播で固定を積む解探し (shift-and-propagate・根の被約費用・twoopt など) の伝播の手間の上限 | N | eff | ○ | 同じ式が 5 か所 (heuristics.rs:2963・3789 も) |
| ENOMOTO_T_MIP_IPM_TIME_FRAC | src/mip/heur_ipm.rs:94 | 0.05 | 内点からの丸めの時間の予算 = 時間の上限 × 0.05 (上限なしなら裸の 10 秒、残りの半分まで) | N | eff | ○ | DET1T の i (既定) で手間で数える (1T の決定性)。外側の根だけ |
| ENOMOTO_T_MIP_IPM_HEUR_LPGATE_MULT | src/mip/heur_ipm.rs:117 | 1.0 | 根の LP の秒が予算 × この倍率を超えたら内点法を始めない | M (analysis/mittelmann_ready_20261103/threads.md) | th | ○ | 既定の ROOTCAP k (rootcap_until があるとき) で通る |
| interior_rounding:α | src/mip/heur_ipm.rs:305 | 1.0・0.8・0.6・0.4・0.2 | 単体法の解と内点の間の直線で丸める点の α (5 つの決め打ち) | N (HiGHS は丸めの変わり目ごと、analysis/noinc_20261222/README.md 5 節) | eff | ○ | 決め打ちにしない案 (linesearchRounding の写し) が 5 節にある |
| ENOMOTO_T_MIP_SHIFTPROP_BACKTRACKS | src/mip/heuristics.rs:377 | 20 | shift-and-propagate の後戻りの回数の上限 | N | stall | ○ | 暫定解がないとき (noinc_like) だけ |
| ENOMOTO_T_MIP_RR_TRIES (randomized_rounding:3) | src/mip/heuristics.rs:525 (呼ぶ所 solver.rs:19966) | 呼ぶ側の数 (根 3、木 1、根のカットの各回 1) | ランダム丸めの試す回数 | N | eff | ○ | tunable の既定は引数そのもの |
| ENOMOTO_T_MIP_DIVE_BACKTRACKS | src/mip/heuristics.rs:652 | 10 | 根のダイビングの後戻りの回数 | N | stall | ○ | 根だけ (木は NODE_DIVE_BACKTRACKS 0 で後戻りなし) |
| ENOMOTO_T_MIP_LS_TIME_FRAC | src/mip/heur_scip.rs:687 | 0.05 (最大 5 秒) | 局所探索の時間の枠 = 時間の上限 × 0.05、最大 5 秒 | N | eff | ○ | 暫定解がないとき (noinc_like) の根 |
| local_search_heur:200×非零 | src/mip/heur_scip.rs:666 | 200 (2e5〜1e8 に切る) | 局所探索の手数の上限 | N | eff | ○ | 同上 |
| ENOMOTO_T_MIP_TWOOPT_CANDS | src/mip/heur_shift.rs:280 | 256 (と 3 巡) | twoopt (既定で入る) の 1 列あたりの相手の候補の数 | N (heur_twoopt に倣う、値の記録なし) | eff | ○ | 外側だけ (サブ MIP では使わない) |
| fj2_search_from:非零×1024・×256 | src/mip/fj.rs:729-730 | 1024・256 | FJ2 の手間の上限 (全体で非零 × 1024、最後の改善から非零 × 256) | H (HiGHS の FJ の写し) | stall | ○ | FJ_EFFORT_MULT (診断、1) が掛かる |
| ENOMOTO_T_MIP_FJ_LP_REPAIR_MAX_VIOL | src/mip/fj.rs:739 | 50 | FJ が解なしのとき、違反行がこの数以下の最良点なら整数列を固定して LP で直す | N | th | ○ | FJ_P3 (既定) の問題で、連続列のある問題だけ |
| ENOMOTO_T_MIP_FJ_MIX_SLICE | src/mip/heuristics.rs:4999、prechain.rs:554 | 0.2 | FJ と Local-MIP の時分けの Local-MIP の 1 切れの秒 | N | eff | ? | 既に動的: MIXSLICE (既定) で直前の FJ の 1 回の秒に置き換わり、使うのは最初の FJ の前だけ |
| ENOMOTO_T_MIP_FJ_MIX_LEAD | src/mip/heuristics.rs:5000、prechain.rs:557 | 0.75 | 良い解を出した側 (先導) に回す時間の取り分 (解がないうちは 0.5 ずつ) | N | w | ○ | 4T の FJ のスレッド・PRECHAIN の worker。1T は PRECHAIN L の最初の窓の中だけ |
| ENOMOTO_T_MIP_FJ_TIME_FRAC・ENOMOTO_T_MIP_PRE1T_FJ_MAX | src/mip/prechain.rs:1272 | 0.05・5.0 | 1T の PRECHAIN L: 最初の前処理の LCG の回の前に FJ・Local-MIP を回す窓 (時間の上限 × 0.05、最大 5 秒、最初の解で止める) | N (ROOTFJ p の窓と同じ値) | eff | ○ | 1T だけ |
| ENOMOTO_T_MIP_PRECHAIN_REFRESH | src/mip/prechain.rs:2018 | 0.8 (行の 0.8 は裸) | 前処理で自由な列 (か行) が 8 割以下に縮んだら FJ・Local-MIP を縮んだ問題に乗り換える | N (analysis/prechain_20261110.md の流れ、値の根拠なし) | th | ○ | 2T 以上。試作 Y (縮み × 秒 ≥ 用意の秒) が閾値なしの置き換え案 |
| ENOMOTO_T_MIP_PRECHAIN_ROOT_KEEP | src/mip/prechain.rs:2070 | 1 | 根に入ってから残す FJ・Local-MIP の本数 | N | eff | ? | 既に動的: PARHOLD c (既定) で空きのコアの数まで増える。2T 以上だけ |
| ENOMOTO_T_MIP_LOCALMIP_SAMPLE_ROWS | src/mip/localmip.rs:785 | 3 | Local-MIP の BMS で選ぶ違反行の数 | C (Local-MIP 論文、記憶から組んだと注にある) | eff | ○ | |
| ENOMOTO_T_MIP_LOCALMIP_SAMPLE_COLS | src/mip/localmip.rs:786 | 64 | BMS の 1 行あたりに見る列の数 (1 手の仕事量の見積もりにも使う) | C (同上) | eff | ○ | |
| ENOMOTO_T_MIP_LOCALMIP_SP | src/mip/localmip.rs:792 | 0.0003 | 正の手がないとき満たされた行の重みを減らす (平滑化) 確率 | C (同上) | w | ○ | |
| ENOMOTO_T_MIP_LOCALMIP_RESTART | src/mip/localmip.rs:793 | 300000 | この手数よくならなければ再出発 | N (論文の手順だが値の記録なし) | stall | ○ | |
| ENOMOTO_T_MIP_LOCALMIP_CHAIN_DEPTH | src/mip/localmip.rs:795 | 32 | 連鎖の手 (既定で入る) の深さの上限 | N | eff | ○ | |
| ENOMOTO_T_MIP_LMIP_SWAP_{ROWS,COLS,PARTNERS} | src/mip/localmip.rs:848-849 | 2・16・4 | 集合分割の行の入れ替えの手 (LMIP_SWAP 既定) の行・列・相手の数 | N | eff | ○ | |
| ENOMOTO_T_MIP_CHAIN_EFFORT_TICKS | src/mip/localmip.rs:1999 | 4 | 連鎖の手の手数を手間 (ticks) に足す倍率 | N | eff | ? | 手間の時計の換算 (TICKFILL c 既定)。変えると手間の期限で止める FJ・Local-MIP の長さが変わる |
| ENOMOTO_T_MIP_LNS_CALL_MIN | src/mip/heuristics.rs:4374 (solver.rs:24084 も) | 0.3 | ALNS-CP の 1 回の手間の期限を分ける切れ、1 回の上限の下限 (0.3 秒に当たる手間) | N | eff | ○ | 外側の木 (TICKS n・ALNS の分ける形が既定) |
| alns_cp:0.5 | src/mip/alns_cp.rs:182 | 0.5 | ALNS-CP の近傍の難しさ d の初め | C (CP-SAT の AdaptiveParameterValue) | eff | ? | 既に動的 (成功・失敗で上下) |
| alns_cp:10 | src/mip/alns_cp.rs:331・352 | 10 | UCB の試しの段 (10 回までは無限大) | C (CP-SAT の GetUCBScore) | stall | ? | 選び方の一部 |
| alns_cp:100・0.9/0.1 | src/mip/alns_cp.rs:361-364 | 100・0.9・0.1 | 利得の平均: 100 回までは単純平均、以後は指数平均 | C (CP-SAT) | w | ? | 選び方の一部 |

### 除外した件数 (c3.tsv の 194 行の内訳)

| 理由 | 行数 | 主なもの |
|---|---|---|
| 載せた | 61 | 上の表 (同じ名前は 1 行にまとめた) |
| 試作 (env_str で入れる・既定の文字に入らない文字の枝だけで使う) | 86 | FIXMORE・FJSUB・HO4_ACFIX・OBJDIVE・PRIMAL_*・SUBCAP_*・TIMEDEP の u/l・SUBMIP_HEUR (SUBHEUR_LM_*)・RINS_FJ_BOOST・S1_RINSWIDE・RENS_HIGHS_*・HEUR4・ROBUST_TS/LNSFREQ・FJLCG_*・FJLCG1T・T1PRIMAL・HYBRID・BLOCKLNS (HEUR_ROLE_FRAC の 3 か所)・LOCKFILL・LSUNIFY・OBJTARGET・LMIP1/2/3・LOCALMIP_PAIR・FJ_LOCALMIP・FJ_CHAIN・SUBFJ・SUBFIX_CAP・BISECT・MINREL・CROSSOVER_FOCUS・MEMBQ・HEURGAP・SUBA_RATE・PLSB・PROPAGG・REGPROBE・SNFMODK・TPRE・TREEFIX・PRECHAIN の Y・ROOTSTOP の r・ROOTLP3 の 3 |
| 既定の道で呼ばれない・既定の回数では通らない | 7 | CROSSOVER_RATE・_FOCUS_FRAC/MIN (Crossover は ALNS_ARMS c か旧 ALNS だけ)、MUTATION_RATE (旧 ALNS の腕、サブ MIP では即やめる)、NOINC_SUBMIP_FRAC2 (外側は TRIES 1)、LCGBANK_FIXB (b が既定外)、CHAIN_EFFORT_TICKS の hash 版 (CHAIN_FAST 既定) |
| 既定 0 = 機能が切 | 5 | ALNS_ARMS 0、DIVE_MULTI_DIV 0 (と中の DIVE_MULTI_MIN)、NODE_DIVE_BACKTRACKS 0、SUBMIP_NOINC_GAP 0 |
| 値を持たない切り替え・方式の選択 | 21 | ALNS 1bi・FJ_OBJSIGN・PARHOLD・IPM_HEUR_GDL・IPM_MODE 0・SUBFIX (2)・SUBFIX_SAME・FP_STAGE3 (2)・PC_INHERIT・SUBMIP_HIGHS_TRIM・MIXSLICE・FJ_NOSOL_EXTEND・LCGBANK_FIX・ROOTLCG・LMIP_SWAP・CHAIN_FAST・ORIGCHK・ROOTLP3・ROOTSTOP (b) |
| 診断 | 5 | FJ_EFFORT_MULT・LCGMEM・OVERRUN_WARN・DIAG_RECUTDUMP_NODES・REFLSYM_TIME |
| 分担外 (カット・伝播・LP、FVQq) | 9 | MCF_MAX_INCONS・MCF_SKIPTRIED・OBJCLQ (2)・SEPLEARN (3)・RACE_IPM_THREADS (2、既定 0 でもある) |
| 計 | 194 | |

補足:
- c3.tsv にない値で、この分担の既定の道にあるのに今回は見ていないもの: solver.rs の根の FJ・Local-MIP の窓 (`ENOMOTO_T_MIP_LOCALMIP_TIME_FRAC`、最大 10 秒、solver.rs:17768 の注)、4T のヒューリスティクス役の `ENOMOTO_T_MIP_HEUR_ROLE_FRAC` (0.25) と木の LNS の `LNS_FREQ`・`LNS_CALL_MULT` (solver.rs:23990-24110)、FP の中の値、ALNS-CP の予算のシグモイド (`alns_budget_frac`)。solver.rs の候補の担当で拾う必要がある。
- サブ MIP の木の中の大近傍探索は、ALNS-CP がサブ MIP では使われない (`!self.params.submip`) ので旧来の 6 本の腕の UCB (heuristics.rs:4410 の係数 0.5) で回る可能性があるが、サブ MIP の木で発見法が回るかは確かめていない (表に載せていない)。

## D. 分担 ? の候補から拾ったもの (495 件のうち 69 件、表は 53 行)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_T_MIP_GR_AUTO_MIN_FRAC | src/mip/mod.rs:398 (使う所: mod.rs:529 gr_restart_for、separation.rs:5305・9444・10380) | 0.01 | 一般整数の列が自由な列のこの割合以上ある問題だけで、G・R (一般整数の implied bound カットなど) と GR_RESTART (再スタートの参照解・裏のカットの後の RINS) を働かせる | M (注: nursesched-sprint02、mzzv42z 2.0%、mod.rs:389-391) | th | ? | カット (FVQq) と再スタート (HNG2) で使う閾値。どちらの分担にするかは FVQq と決める |
| ENOMOTO_T_MIP_PRESOLVE_WORK_LP_SECS | src/mip/mod.rs:4042 | 30.0 秒 (時間上限の半分まで) | 前処理の LP による固定の時間の安全網 | N | safe | × | PRESOLVE_WORK (既定) で打ち切りは手間で決まる。LP_PROBE_TIME_FRAC (0.05) はこの値に置き換わる |
| ENOMOTO_T_MIP_PRESOLVE_WORK_LP | src/mip/mod.rs:11014 | 1.25e9 | LP による固定の最初の LP の手間の上限 (反復 × (行 + 列 + 非零)) | N (注: 60 秒の時間上限での 3 秒に当たる値) | eff | × | 段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_LP_PROBE_ITER_MULT | src/mip/mod.rs:11173 | 2.0 (+ 5000) | 列を試す LP の反復の総予算 = 根の LP の反復 × 2 + 5000 | N | eff | × | + 5000 は裸の数。段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| lp_probe:200〜2000 | src/mip/mod.rs:11174 | 根の LP の反復 / 4 を [200, 2000] に収める | 子の LP 1 本の反復の上限 | N | eff | ○ | 裸の数。LPPROBE_FIX `c` (試作) のときだけ効き目で縮める |
| ENOMOTO_T_MIP_LP_PROBE_PASSES | src/mip/mod.rs:11175 | 3 | 列を試す巡の回数の上限 | N | stall | × | 段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_PRESOLVE_WORK_LP_GIVEUP_COLS | src/mip/mod.rs:11182 | 8 列 | 固定が 0 のままこの列数を試したらやめる | M (注: drayage-100-23・roll3000・cvs16r128-89) | stall | × | LP_PROBE_GIVEUP (20) は min を取るので隠れていて効かない。段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_LP_PROBE_GIVEUP_TIME_MULT | src/mip/mod.rs:11197・11206 | 1.0 | 固定が 0 のまま、最初の LP の反復・手間のこの倍を使ったらやめる | M (注: cvs16r128-89) | stall | × | 11185 の秒で決める形は、WORK で無限大に置き換わる。段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_PRESOLVE_WORK_LP_GIVEUP | src/mip/mod.rs:11197 | 2.0e7 | あきらめの手間に足す分 (÷ (行 + 列) で反復に直す) | N (注: 0.1 秒に当たる値) | stall | × | 段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_PREPAR_LP_BSZ_MAX | src/mip/mod.rs:11284 | 16 | PREPAR `l` (既定) で、塊の大きさを倍にしていく上限 | N | eff | × | PREPAR_BLOCKS は stage1 にある。サブ MIP のスレッドでは使わない。段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_PRESOLVE_WORK_LP_BASIS | src/mip/mod.rs:11506 | 1.5e8 | 最初の LP を「遅い」(基底の渡し方を変える) とみなす手間 | N (注: 1 秒に当たる値) | th | × | LP_PROBE_BASIS_SECS (1.0) は WORK で置き換わる。段 2 で訂正: ROOTLPP 既定 `twx` の `x` で呼ばれない (既定の道を通らない) |
| ENOMOTO_T_MIP_ORBGRP_WORK | src/mip/mod.rs:7254 | 5e7 | 群の構造からオービトープを作る探索の手間の上限 | N | eff | ○ | ORBGRP 既定 `m`。ORBGRP_WORK_LAZYK (2e9) は試作 |
| ENOMOTO_T_MIP_ORBGRP_MAXS | src/mip/mod.rs:7255 | 256 | 同じ探索で扱うオービトープの大きさ s の上限 | N | safe | ? | 上限の意味が手間か記憶かは読み切れていない (ORBGRP_MEM は stage1 で safe) |
| ENOMOTO_T_MIP_ORBPP_MIN_ROWS | src/mip/mod.rs:7449・7507 | 3 | 静的に扱う (根で固定する) 0-1 オービトープの行数の下限 | S (orbitope_pp の形、注) | th | ○ | ORBPP 既定 `cond` |
| ENOMOTO_T_MIP_ORBPP_MIN_COLS | src/mip/mod.rs:7453・7508 | 10 | 同じく列 (入れ替える組) の数の下限 | M (analysis/vsscip_slow_20261118/g1/scan.txt) | th | ○ | 注: 働くのは 3・6・37 列だけなので間の 10 にした |
| ENOMOTO_T_MIP_TREE2_FORCEQ_MAXLEN | src/mip/mod.rs:8535 | 1000 | 強制等式から 2 項等式を作る行の長さの上限 | N | eff | ○ | TREE2_FORCEQ 既定 `1` |
| ENOMOTO_T_MIP_ENUM_ADAPT_A・_B | src/mip/mod.rs:15016 (enum_adapt_continue)・15040・15569 | 8.0・-0.09 | 列挙のかけ直しを続けるかを決めるシグモイドの傾きと中心 (効率の log10) | N | w | ? | 既に動的 (縮みの効率で決める)。15040・15569 の途中で止める判定は、PRELCG の手間の上限 (pcap) があるときは通らない |
| ENOMOTO_T_MIP_ENUM_ROWS・_FAILS | src/mip/mod.rs:15390・15391 | 400・6 | 列挙する行の数と空振りの回数の上限 | N | stall | ? | ENUM_ADAPT `z` (既定) で、最初の列挙だけ上限つき。PRELCG の手間の上限 (pcap) があるときは使わない |
| ENOMOTO_T_MIP_DOMCOL_MAX_PAIRS | src/mip/mod.rs:16579 | 1e6 | 支配された 0-1 列を探すときに調べる組の上限 | N | eff | ○ | DOMCOL 既定 `1` |
| ENOMOTO_T_MIP_DOMCOL_PRED_MAX_PAIRS | src/mip/mod.rs:16721 | 1e6 | 同じく pred の組の上限 | N | eff | ○ | DOMCOL_PRED 既定 `1` |
| ENOMOTO_T_MIP_DOMCOL_REV_MAX_PAIRS | src/mip/mod.rs:16794 | 5e7 | 逆向きの組の上限 | M (注: rail507 で 26 本、上限なしで 9428 本・13 秒。SCIP domcol と比べた) | eff | ○ | DOMCOL_REV 既定 `1` |
| ENOMOTO_T_MIP_POSTSOLVE_REPAIR_SECS | src/mip/mod.rs:6334 | 2.0 秒 (時間上限の方が大きければそちら) | 前処理から戻した解の修理にかけてよい時間の下限 | N | safe | × | POSTSOLVE_REPAIR 既定 `1` |
| ENOMOTO_T_DENSE_DENSITY_THRESHOLD (const DENSE_DENSITY_THRESHOLD) | src/mip/solver.rs:8955 (dependent_equalities、DEPDROP `sa`)、src/presolve/redundancy.rs:96・124、src/params.rs:931 | 0.03 | 従属な等式を探すとき、等式行の密度がこれを超えれば密 QR、以下なら疎な消去を使う | N | th | ○ | 密 QR は途中で止められない (solver.rs:8935 の注) |
| ENOMOTO_T_MAX_FILLIN (const MAX_FILLIN) | src/presolve/aggregator.rs:327・1105、src/params.rs:842 | 10 | 列 1 本を消すときに増えてよい非零の上限 | H (presolve_substitution_maxfillin) | eff | ○ | |
| ENOMOTO_T_SUBSTITUTION_PIVOT_RATIO・_CS_・_FV_ (const SUBSTITUTION_PIVOT_RATIO) | src/presolve/aggregator.rs:287・1042、colsingleton.rs:305、freevar.rs:132・201、src/params.rs:832 | 1e-2 | 代入で消すときのピボットの相対の下限 (\|係数\| ≥ この値 × 行の最大) | N | tol | × | 同じ const を 3 つの名前で読む |
| ENOMOTO_T_MIP_CS_OBJ_PIVOT_RATIO | src/presolve/colsingleton.rs:303 | 1e-6 | 費用を持つ連続列の列シングルトンを代入するときのピボットの下限 (FJ_P3 の前処理だけ) | M (注: physiciansched6-2) | tol | × | 4T だけ (FJ のスレッドの FJ_P3 の前処理) |
| parallelcols:64 (ENOMOTO_T_PRESOLVE_PARALLEL_KEPT_TRIES) | src/presolve/parallelcols.rs:242 | 64 | 平行な列の群ごとに、併合先を選び直す回数の上限 | M (注: swath1) | eff | ○ | `tunable!` でなく `std::env::var` で読む。q2.tsv の外 |

### B. 根の段の流れ・再スタート (src/mip/solver.rs)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_MIP_S3GAP | src/mip/solver.rs:474 (使う所 19741) | 0.002 | 外側の根で、暫定解と根の下界の相対の間隙がこれ未満なら、重い根のヒューリスティクス (RENS・RINS・ダイビングなど) を回さない | M (analysis/vsscip_slow_20261118/small3/) | th | ○ | 名前が `ENOMOTO_T_` でない (`tunable!` で読む)。サブ MIP では使わない |
| ENOMOTO_T_MIP_ERWAIT_BGWAIT | src/mip/solver.rs:20425 | 2.0 秒 | 早めの再スタートが決まった根で、裏のカットを待つ時間の上限 | N | eff | ? | ERWAIT `b`・`k` (既定 `sbkc`)。裏のカットを待つ値なので FVQq の分担とも重なる |
| ENOMOTO_T_MIP_TREE_RESTART_MAX_NODES | src/mip/solver.rs:21528 | 2000 | 木の中の再スタートを許す、主のノード数の上限 | N | th | ○ | INC2・RSTCRIT `t` (どちらも試作) のときはこの上限を見ない |
| ENOMOTO_T_MIP_RSTCRIT_NNZ | src/mip/solver.rs:39642 | 0.05 | 新たに固定された列の非零が、根の始めに自由だった列の非零のこの割合未満なら再スタートしない | M (analysis/rstcrit_20261111.md) | th | ○ | 注は「試作、既定では使わない」だが、env_def の既定 `n` で効いている (注と値が食い違う)。TREE_NNZ・ALL_NNZ・MINRED (`t`・`a`・`m`) は既定の文字にない |
| ENOMOTO_T_MIP_TREE_RESTART_GUARD_KCUTS | src/mip/solver.rs:45480 (45469 は `k` の枝) | 50 | ガード `K`: 固定が少なく、効いているカットの行が max(50, KFRAC × 行) 未満なら再スタートを止める | N | th | ○ | 既定のガードは `KR`。KFRAC (0.1) は stage1 にある。GUARD_NODES (300、`n`) は既定外 |
| ENOMOTO_T_MIP_GAP1_PROBE_ROUNDS | src/mip/solver.rs:36188 | 20 | 根の後の、打ち切り値つきの LP プロービング (ROOTLPP、既定) の巡の上限 | N | stall | ○ | GAP1_PROBE_MAX_GAP (1e-3) は gap1_lp_probe の中だけで、ROOTLPP が既定なので通らない |

### C. 解探し・サブ MIP・FJ・Local-MIP (src/mip/solver.rs・src/mip/heuristics.rs)

| 名前 | 場所 | 値 | 役割 | 出どころ | 種類 | 対象 | 備考 |
|---|---|---|---|---|---|---|---|
| ENOMOTO_T_MIP_LOCALMIP_TIME_FRAC (と `.min(10.0)`) | src/mip/solver.rs:17774 (根の FJ のスレッド)、42318 (attach_prechain) | 時間上限 × 0.1、最大 10 秒 (時間上限がなければ 10 秒) | 根の FJ・Local-MIP のスレッドで Local-MIP に使う時間の上限 | N | eff | ○ | 4T だけ (FJ のスレッドは mip_threads() > 1 のときだけ)。FJ_LMIP_MIX (既定) と PRECHAIN `ebLib` (既定) の両方で使う。壁時計で数える |
| ENOMOTO_T_MIP_LMBOOST_RECENT | src/mip/solver.rs:42584 | 0.5 | 最後の Local-MIP の改善が、経過時間のこの割合より後なら LMBOOST を使う | N | th | ○ | 4T だけ (FJ のスレッドが要る)。LMBOOST 既定 `1` |
| ENOMOTO_T_MIP_LMBOOST_MIN_SECS | src/mip/solver.rs:42585 | 10.0 秒 | 根のカットのループの終わりがこの秒より後のときだけ使う | M (注: 58 問で drayage-25-23・p0201・qnet1 が 5〜10 秒遅れた) | th | ○ | 4T だけ |
| ENOMOTO_T_MIP_LMBOOST_GAP | src/mip/solver.rs:42586 | 0.1 | 暫定解と根の下界の相対ギャップがこれ以上のときだけ使う | N | th | ○ | 4T だけ |
| ENOMOTO_T_MIP_LMBOOST_THREADS | src/mip/solver.rs:42608 | スレッド数 − 2 (下限 1) | 足す Local-MIP のスレッドの数 | N | eff | ○ | 4T だけ |
| ENOMOTO_T_MIP_LMBOOST_FRAC | src/mip/solver.rs:42649 | 時間上限 × 0.25 (時間上限がなければ 60 秒) | LMBOOST を続けてよい経過時間の上限 | N | eff | ○ | 4T だけ。主のスレッドはその間待つ |
| ENOMOTO_T_MIP_LMBOOST_STALL | src/mip/solver.rs:42650・42674 | 経過 × 0.5 (下限 2 秒) | 改善のない時間がこれを超えたら止める | N | stall | ○ | 4T だけ。下限 2 秒、待ちの確認 20 ms おき、Local-MIP 1 回 0.2 秒は裸の数。どれも壁時計 |
| ENOMOTO_T_MIP_FIND_THREAD_FRAC・_MAX | src/mip/solver.rs:19252 (解発見スレッド)、42999 (par4_spawn)、43667 (make_shave_shared) | 残り × 0.3、最大 20 秒 | 解発見スレッドの時間の予算 | N | eff | ○ | 4T だけ (threads > 2、FJ の解が悪いときなど)。par4_spawn・shave は試作の道で同じ式を使う |
| ENOMOTO_T_MIP_RHBUDGET_PUMP_Q | src/mip/solver.rs:20100 | 0.01 | Feasibility Pump の LP 反復の予算 = それまでの LP 反復 × 0.01 + OFS | S (maxlpiterquot) | eff | ○ | RHBUDGET 既定 `1`、RHBUDGET_SUB `1` でサブ MIP の根でも使う。DIVE_Q・OFS は stage1 にある |
| feasibility_pump:1000+5×root_iters | src/mip/heuristics.rs:1173 | 1000 + 5 × 根の LP の反復 | FP の反復の予算の上限 (RHBUDGET の予算と比べて小さい方) | N | eff | ○ | 裸の数 |
| feasibility_pump:100 | src/mip/heuristics.rs:1186 | 100 回 | FP の回の上限 | N | stall | ○ | 裸の数 |
| feasibility_pump:0.4+0.2r | src/mip/heuristics.rs:1200 | 0.4〜0.6 (乱数) | 整数列の丸めの閾値 | N | w | ? | 裸の数 |
| feasibility_pump:10・2 | src/mip/heuristics.rs:1216・1218 | 10 列・2 回 | 循環したとき乱数で反転する列の数と、反転をやり直す回数 | N | eff | ? | 裸の数 |
| feasibility_pump:0.9・1e-3 | src/mip/heuristics.rs:1302・1294 | 0.9・1e-3 | 目的を混ぜる重み α の毎回の減衰と、混ぜるのをやめる下限 (Objective FP) | N | w | ○ | 裸の数 |
| fp_stage3_cap:0.1・10 | src/mip/heuristics.rs:1371 | 残り × 0.1、最大 10 秒 | FP の第 3 段 (FP_STAGE3 `m`・FP_STAGE3_LS `a` が既定なので FJ2・Local-MIP で解く) の時間の上限 | S (SCIP heur_feaspump の stage 3、注) | eff | ○ | 外側の求解だけ (`m`)。壁時計 (SUBMIP_TICKS `f` は試作)。注では min relaxation と同じ値 |
| ENOMOTO_T_MIP_RENS_MORE_NODES_GAP | src/mip/solver.rs:20242 | 0.005 | 根の RENS がノード上限で止まり、根の後もギャップがこれを超えるならやり直す | M (analysis/rens_more_real_20261101.md、注: binkar10_1) | th | ○ | |
| ENOMOTO_T_MIP_RENS_MORE_NODES_MULT (と _SUB_MULT) | src/mip/solver.rs:20243・20244 | 4.0 | やり直す RENS のノード上限の倍率 | M (同上) | eff | ○ | SUB_MULT の既定は MULT と同じ値 |
| ENOMOTO_T_MIP_SUBMIP_OUTCOME_MIN_NODES | src/mip/solver.rs:22177 | 50 | 根のサブ MIP の成果連動の打ち切り (前の改善から同じだけ進んで良くならなければ止める) で、最低限進めるノード数 | N | stall | ○ | サブ MIP の中だけで効く。既に成果連動の仕組みの中 |
| ENOMOTO_T_MIP_HEUR_TRIG_NODES | src/mip/solver.rs:26685 | 100 | ヒューリスティクス役の判定 (mu、既定) を始めてよい、全体のノード数の下限 | N | th | ○ | 4T だけ。WARM_FRAC (stage1) と組で使う |
| run:/20+10000 (木の丸めの予算) | src/mip/solver.rs:23929 (使う所 24181) | LP の反復の累計 / 20 + 10000 | 木の中のランダム丸め (待ち行列から取ったノード) の反復の予算 | N | eff | ○ | 裸の数 |

### 495 件の内訳

| 分け方 | 件数 | 主なもの |
|---|---|---|
| 拾った (上の表) | 69 | 表の 53 行に、同じ名前・同じ役割の使い場所をまとめた。q2.tsv の外から足した裸の数・値 9 行は数に入れていない |
| 分担外 (FVQq: カット・分枝・ノード選び・潜り・伝播・木の LCG と節の共有・LP) | 121 | NB5・NB・DFSPQ・DFSBB (潜り・ノード選び)、SBAD・SB・ROOTSB (分枝)、CW_RAMP・CW_DYN (衝突の重み)、PROOF_POOL・TREE_SHARE (節の共有)、D2B・BG_DETERM・BG_CUTS (カット)、PROBE_BASIS_GUARD・ROOT_BASIS_FIX・ROOTLP_BOTH・CHUZC1・PARTIAL_TAU・スケーリング (LP)、TREE_SYNC・BALANCE・RACE (4T の木)。記憶の見張り MEM2_FRAC・MEMCAP_* 6 件もここに数えた (どちらの分担にも書かれていない。どれも safe) |
| 試作 (env_str の試作、既定の文字にない文字の枝だけで使う) | 110 | TPRE 9、SUBCAP 8、OPTFACE 12、NOINC 5、PROOF_* 6、ROBUST_TS・LNSFREQ・ROLE、ZIROUND、BISECT、LCG2、GREDUNDANT、MC11FIX2、ROLE_LMIP 3、PRECHAIN_W 2 (PRECHAIN の既定 `ebLib` に `W` がない)、RSTCRIT の `t`・`a`・`m` 3、SUBA_NOIMP、SUBMIP_NOSOL_NODES 3、LP_PROBE_FINISH・FIRST 系 3、ROOTCAP_P_MULT (`q`)、CLQACT・SPARSIFY・BIGM・TIGHTEN_VUBS・CLQPRB `h`・ORDINV・PROBE_STRENGTHEN |
| 診断 | 21 | DIAG_*・DEBUG_LMIP・CUBEDIAG・PCLOG・MEMB_DIAG・POOL1/2_DIAG・TREE_DIAG・CLQTAB_TIME (census)・TICKS_W_DIAG・MIP_SEED |
| 既定 0 = 切 | 9 | ROOT_DIVE_TIME_FRAC・ROOT_DIVE_FRAC・TUBR_MIN_SHARE・MEM2_BUDGET_MB・MEMCAP_MB・TREE_DONATE_HALF_SECS・DUALEQ_MINRED・GAP1_PROBE_BOTH・SCALE_NOBOUNDS |
| 切り替えの文字 (env_def の文字そのもの、1/0 の切り替えの tunable) | 136 | env_def 122 件全部と、POLISH_NEED・DUALEQ_ABS・FORCEQ_NEGLIGIBLE・SUBST_CLAMP・DOUBLETON_TERM_RANGE・DUALFIX_COST_RANGE・PARALLELCOLS_COST_RANGE・OPPOSITE_PAIR_ABS・ROWSINGLETON_PRECISION/NARROW_KEEP・SCALE_UNIT_FAST・POLISH_NEED_FINAL・DUALEQ_NEED2 などの 1/0 の tunable 14 件 (ENOMOTO_MIP_THREADS (0 = 自動) を含む。ENOMOTO_MIP_TREEFAST など FVQq の分担の env_def もここに数えた) |
| 既に stage1_HNG2.md にある (表の行か除外の表で判定済み) | 21 | G5SEQ_C・PREPAR_BLOCKS・RHBUDGET_OFS 2・GAP1_PROBE_TIME_FRAC・ITERMULT・ROOT_OBJ_PROBE_* 5・RESTART_FIRST_FAC・RESTART_FAC (除外の表)・BB_EVERY・BB_EVERY_INC・PROOF_BB_EVERY (前書き)・PRESOLVE_WORK_BUDGET・LARGE_PRESOLVE_MIN_ROWS・PRESOLVE_REL_TOL・SPLIT_G・FIXPOINT・EXTRA_ROUNDS_LARGE (除外の表) |
| その他 (既定の道で別の値に置き換わる・通らない) | 8 | LP_PROBE_TIME_FRAC・LP_PROBE_BASIS_SECS・LP_PROBE_GIVEUP_TIME_MULT の秒の形 (PRESOLVE_WORK で置き換わる)、LP_PROBE_GIVEUP (min で 8 に隠れる)、GAP1_PROBE_MAX_GAP (ROOTLPP 既定で通らない)、TREE_RESTART_GUARD_NODES (ガード `n` は既定外)、PRESOLVE_ROUNDS 2 (従来モードだけで、既定の不動点モードでは使わない) |
| 計 | 495 | |

補足:
- 注と値が食い違うもの: `RSTCRIT_NNZ` (注は「試作、既定では使わない」だが env_def の既定 `n` で効いている)。
- 1T の決定性に響くもの: LMBOOST・LOCALMIP_TIME_FRAC・FP の第 3 段の上限は壁時計の秒で数える。ただし LMBOOST・LOCALMIP は 4T だけで使う。FP の第 3 段は 1T でも通る。
