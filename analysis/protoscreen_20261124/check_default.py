"""既定の動きが変わっていないかの確かめ: python check_default.py [環境変数=値 ...]
入れた当方 (pip install -e . した分岐の先端) で、学習・計測と重ならない P の 6 問を 1 スレッド・種 1・上限 200 秒 (決定的) で解き、状態・ノード数・目的値を
基準と比べる。基準は analysis/losses_20261123/res_pgocheck.jsonl の lto_v3 の回 (40be041e4 のソース、今回のふるい分けの試作の多くが入る前。
作り方 (LTO・target-cpu) は道筋を変えないことを buildopt・losses 3.1 節で確かめてある)。
環境変数を渡すと、その設定で解いて基準と比べる (試作を入れたときにどこから道筋が変わるかを見る用)。
**設定は必ず引数 (`ENOMOTO_…=値`) で渡す。** 既定の確かめなので、呼んだ側の環境にある `ENOMOTO_` で始まる環境変数はすべて外して解く
(`ENOMOTO_LU_REFAC_BAL=0 python check_default.py` は効かない。`python check_default.py ENOMOTO_LU_REFAC_BAL=0` と書く)。
外した環境変数は、始めに名前と値を標準エラーに出す (2026-11-27、黙って無視しないように)。
2026-11-25: POLISH_STRICT=2 + POLISH_WARM=d の既定化で mik-250-20-75-4 のノード数が変わった (6333 → 6261、目的値は同じ) ので、
基準を `ref_default.json` (既定化の後のソースで、この台本で解いた 6 問) に取り替えた。前の基準は `--old` で使う
(`ENOMOTO_MIP_POLISH_STRICT=0 ENOMOTO_MIP_POLISH_WARM=0` を付けると前の基準と全部一致する)。
2026-11-25 (2 回目): `ENOMOTO_MIP_GLOBALFIX=abc` の既定化で mik-250-20-75-4 のノード数が変わった (6261 → 6157、目的値は同じ。2 回解いて同じ) ので、
`ref_default.json` を書き直した。`ENOMOTO_MIP_GLOBALFIX=0` を引数で渡すと前の基準 (6261) と全部一致する (analysis/globalfix_20261124 5 節)。
2026-11-25 (3 回目): `ENOMOTO_MIP_OBJ_PROP=1` + `ENOMOTO_MIP_OBJ_PROP_INT=1` の既定化で mik-250-20-75-4 (6157 → 5856)・markshare_4_0 (236024 → 272319) の
ノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_OBJ_PROP=0` を引数で渡すと 2 回目の基準と全部一致する
(analysis/objprop_20261124 6 節)。
2026-11-26: `ENOMOTO_MIP_POLISH_FINAL` (研磨は返す前の 1 回だけ = `POLISH_WARM=e` + `ROOTPAR_PH=gj`) の既定化で mik-250-20-75-4 のノード数が変わった
(5856 → 6277、目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_POLISH_FINAL=0` を引数で渡すと前の基準と全部一致する
(analysis/rootpar_ph_20261126 の 5.11 節)。
2026-11-27: `ENOMOTO_MIP_PATHH_SLACK=1` の既定化で exp-1-500-5-5 (7 → 5)・qnet1 (3 → 4)・mik-250-20-75-4 (6277 → 3703) のノード数が変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_PATHH_SLACK=0` を引数で渡すと前の基準と全部一致する
(analysis/rootbound_20261126 5 節)。
2026-11-27 (2 回目): `ENOMOTO_MIP_ALNS=1b` (alnsc の形) の既定化で mik-250-20-75-4 (3703 → 3657)・markshare_4_0 (272319 → 248404) のノード数が変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_ALNS=0` を引数で渡すと前の基準と全部一致する
(analysis/alns_20261126 10 節)。
2026-11-27 (3 回目): `ENOMOTO_LU_REFAC_BAL=k` (再分解を分解と求解の手間の釣り合いで決める) の既定化で exp-1-500-5-5 (5 → 9)・mik-250-20-75-4 (3657 → 3937)・
markshare_4_0 (248404 → 240417) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_LU_REFAC_BAL=0` を引数で渡すと
前の基準と全部一致する (analysis/lpgap_20261126 9.10 節)。
2026-11-27 (4 回目): `ENOMOTO_MIP_PRR_TIGHT=o` の既定化では 6 問とも基準と一致した (道筋が変わらない) ので、`ref_default.json` は書き直していない
(analysis/rootbound_20261126 6 節)。
2026-11-28: `ENOMOTO_MIP_DUALEQ=1` の既定化でも 6 問とも基準と一致した (6 問の前処理で等式にする行がない) ので、`ref_default.json` は書き直していない
(analysis/dualeq2_20261127 6 節)。
2026-11-28 (2 回目): `ENOMOTO_MIP_RSTLOOSE=tpci` の既定化で mik-250-20-75-4 のノード数が変わった (3937 → 3287、目的値は同じ。2 回解いて同じ) ので、
`ref_default.json` を書き直した。`ENOMOTO_MIP_RSTLOOSE=0` を引数で渡すと前の基準と全部一致する (analysis/rootrestart_20261126 10 節)。
2026-11-28 (3 回目): `ENOMOTO_MIP_ENUM_ADAPT=1st`・`ENOMOTO_MIP_NODEROWS_ADAPT=r0k23p`・`ENOMOTO_MIP_NRA_SHARE=1` の既定化で mik-250-20-75-4
(3287 → 3277)・markshare_4_0 (240417 → 265575) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
`ENOMOTO_MIP_ENUM_ADAPT=0 ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_NRA_SHARE=0` を引数で渡すと前の基準と全部一致する (analysis/base1_20261128 8 節)。
2026-11-29: `ENOMOTO_MIP_RESTORE_MAP=b` + `ENOMOTO_MIP_HL2_D2=r` (待ち行列のノードの保存した基底で効いていて外されたカットを足し直し、保存した基底を
そのまま置く) の既定化で mik-250-20-75-4 (3277 → 5065)・markshare_4_0 (265575 → 255209) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、
`ref_default.json` を書き直した。`ENOMOTO_MIP_RESTORE_MAP=0` を引数で渡すと前の基準と全部一致する (analysis/nodewarm_20261129)。
2026-11-30: `ENOMOTO_MIP_ALNS=1bi` (1 スレッドの ALNS の予算を経過の差分ごとに積む) + `ENOMOTO_MIP_NRA_K2Y=1` の既定化で mik-250-20-75-4 のノード数が変わった
(5065 → 5017、目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_ALNS=1b` を引数で渡すと前の基準と全部一致する
(`NRA_K2Y` は 6 問の道筋を変えない。analysis/whyoff_20261130 6 節)。
2026-11-30 (2 回目): `ENOMOTO_MIP_DEGEN_BRANCH=l` の既定化で markshare_4_0 のノード数が変わった (255209 → 216850、目的値は同じ。2 回解いて同じ) ので、
`ref_default.json` を書き直した。`ENOMOTO_MIP_DEGEN_BRANCH=0` を引数で渡すと前の基準と全部一致する (analysis/degenbr_20261130 7 節)。
2026-12-01: `ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pu` (外した行の戻り方で外す強さを決める `u`) の既定化で mik-250-20-75-4 のノード数が変わった
(5017 → 3969、目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_NODEROWS_ADAPT=r0k23p` を引数で渡すと前の基準と
全部一致する (analysis/whyoff_20261130 9 節)。
2026-12-01: `ENOMOTO_MIP_FORCEQ_INT=1` の既定化でも 6 問とも基準と一致した (6 問の前処理で該当する行がない) ので、`ref_default.json` は書き直していない
(analysis/presaigio_20261201 6 節)。
2026-12-02: FJ2 の目的の符号の直し (既定、`ENOMOTO_MIP_FJ_OBJSIGN`、正しさの直し) で markshare_4_0 のノード数が変わった (216850 → 331871、目的値は同じ 1。
2 回解いて同じ) ので、`ref_default.json` を書き直した。FJ2 の解が良くなり (最初の暫定解 2779 → 55)、そこからの木の道筋が変わったもの。
`ENOMOTO_MIP_FJ_OBJSIGN=0` を引数で渡すと前の基準と全部一致する (analysis/lsboost_20261202 0 節)。
2026-12-03: `ENOMOTO_MIP_WPROD` (分枝の得点の積を重み付き幾何平均 min^0.4·max^0.6 に) の既定化で qnet1 (4 → 23)・mik-250-20-75-4 (3969 → 4129)・
markshare_4_0 (331871 → 423181) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_WPROD=0` を引数で渡すと
前の基準と全部一致する (analysis/survey_20261202 7 節)。
2026-12-03: `ENOMOTO_MIP_PREMARG=rdg` + `ENOMOTO_MIP_FACEEFF=1` (前処理の打ち切りと面の頂点の分離の効率の判定、P の candp の `pre`) の既定化でも (WPROD の既定化の後の基準と)
6 問とも一致した (6 問の前処理で打ち切る段がなく、根の面の頂点の分離の判定も道筋を変えない) ので、`ref_default.json` は書き直していない
(analysis/longpre_20261202 5 節)。
2026-12-03: 既定の候補 cand4 (`ENOMOTO_MIP_DEPDROP=s`・`ENOMOTO_MIP_ROWDOM=1`・`ENOMOTO_MIP_GFRST=1`・`ENOMOTO_MIP_VB_RELAX=1`) の既定化で
exp-1-500-5-5 (9 → 1)・qnet1 (23 → 12、WPROD・PREMARG・FACEEFF の既定化の後) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。4 つとも `=0` を
引数で渡すと前の基準と全部一致する (analysis/candabl_20261202 4 節)。
2026-12-04: ROWDOM の止め方 (analysis/rowdom_mem_20261203 5 節。DEPEQ の密 QR と同じく、見込みの秒が前処理の残りを越えるか、得の上限 ÷ 見込みの手間 が
前処理の限界の効率を下回るなら始めない) で、qnet1 (12 → 10) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
qnet1 の最初の求解で ROWDOM が効率の比べで始まらず、前の形なら外していた 6 側を外さなくなったもの (親の判断 (a)、道筋の違い)。
2026-12-04 (2 回目): candp2 の all (`ENOMOTO_MIP_OBJSTEP_DEC=1`・`OBJINT=hfcldr`・`WAITPRUNE=1`・`GAP1=uw`・`ALNS_TREE0=1`・`SUBFIX_SAME=1`・
`G5SEQ_SCALE_CAP=1`・`RHBUDGET_SUB=1`・`VBCLQ=eg`・`LSBOOST=o`・`COMPSPLIT=1f`) の既定化で mik-250-20-75-4 (4129 → 3615)・markshare_4_0 (423181 → 208456)
のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。主に GAP1 の `w` (両方) と LSBOOST の `o` (markshare)。
11 個を前の値 (`OBJSTEP_DEC=0 OBJINT=hfc WAITPRUNE=0 GAP1=u ALNS_TREE0=0 SUBFIX_SAME=0 G5SEQ_SCALE_CAP=0 RHBUDGET_SUB=0 VBCLQ=e LSBOOST=0 COMPSPLIT=1`、
どれも `ENOMOTO_MIP_` を付ける) で引数に渡すと前の基準と全部一致する (analysis/candp2_20261203 7 節)。
`--save` で今の結果を `ref_default.json` に書く (既定の道筋を変えたときだけ。理由をここに書き足す)。
2026-12-04: `ENOMOTO_MIP_CUTSEL_PROBE_WORK=1` (カットの選び方の試しを手間で数え、伸びそのもので比べる。B1) の既定化で exp-1-500-5-5 のノード数が変わった
(1 → 0、目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_CUTSEL_PROBE_WORK=0` を引数で渡すと前の基準と全部一致する
(同じ日の FEAS_EARLY_SPLIT・BG_DETERM_WAITCUT・PROBE_SEQ は 1 スレッドの道を変えない。analysis/speedup_20261204 7 節)。
2026-12-04 (2 回目): `ENOMOTO_MIP_LCGBANK=pi` の既定化では 6 問とも基準と一致した (道筋が変わらない。`=0` でも一致) ので、`ref_default.json` は書き直していない
(analysis/lcg_20261202 26 節)。
2026-12-04 (3 回目): `ENOMOTO_MIP_LSBOOST` の既定 `o` → `od` (Local-MIP の重み上げの DDFW の寄付) の既定化でも 6 問とも基準と一致した
(`=o` でも一致) ので、`ref_default.json` は書き直していない (analysis/lsboost_20261202 14 節)。
2026-12-06: `ENOMOTO_MIP_GAP1_FFADAPT=e` の既定化と `ENOMOTO_MIP_VBCLQ` の既定 `eg` → `e` でも 6 問とも基準と一致した
(道筋が変わらない) ので、`ref_default.json` は書き直していない (analysis/regress_20261205 の ff_adapt.md 6 節)。
2026-12-06 (2 回目): `ENOMOTO_MIP_LCGBANK` の既定 `pi` → `pieqo` でも 6 問とも基準と一致した (道筋が変わらない) ので、`ref_default.json` は書き直していない
(analysis/lcg_20261202 40 節)。
2026-12-06 (2 回目): `ENOMOTO_MIP_IMPLBD_CLQ`・`ENOMOTO_MIP_TREE0DROP` の既定化でも 6 問とも基準と一致した (道筋が変わらない) ので、
`ref_default.json` は書き直していない (analysis/clqp_20261206)。
2026-12-06 (3 回目): `ENOMOTO_MIP_SYMFAST=r` (対称性の検出の最初の細分化を分割の細分化の形に) の既定化でも 6 問とも基準と一致した
(分割が同じなので道筋が変わらない)。`ref_default.json` は書き直していない (analysis/symprof_20261206)。
2026-12-06 (4 回目): `ENOMOTO_MIP_SYMFAST` の既定 `r` → `rp` (探りと深い探索を分割の構造の上で) でも 6 問とも基準と一致した。
`ref_default.json` は書き直していない (analysis/symprof_20261206 の 5 節)。
2026-12-10: `ENOMOTO_MIP_CONFBUMP=b` (衝突の点数の 1 回の上げ幅を説明の長さで割る) の既定化で mik-250-20-75-4 (3615 → 3829)・markshare_4_0
(208456 → 365903) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_CONFBUMP=0` を引数で渡すと
前の基準と全部一致する (analysis/cwrefit_20261210 6 節)。
2026-12-10: 根の周りの既定化 (`ENOMOTO_MIP_PRELCG=APQJUK`・`ENOMOTO_MIP_ROOTLCG=lo`。`ROOTRESTART2=me`・`ROOTLPP=twx` は保留、
親の依頼・利用者の承認、analysis/prelcgeff_20261209) で exp-1-500-5-5 (0 → 5)・qnet1 (10 → 5)・mik-250-20-75-4 (3829 → 6931) のノード数が変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。2 つとも `=0` を引数で渡すと、merge した相手の先端 (ec921e797) と同じく
mik-250-20-75-4 だけ 3801 (基準 3829、相手の先端そのものでも 3801。根の既定化の前からのずれ) で、ほかは一致する。merge の後の数は mik-250-20-75-4 6931。
2026-12-11: `ENOMOTO_MIP_LCGBANK=pieqo6R` (r3 + LCG 由来の印のノード単位の手柄と、窓の効率で戻す倍々の試し直し) の既定化で mik-250-20-75-4
(6931 → 6173) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_LCGBANK=pieqo` を引数で渡すと
前の基準と全部一致する (analysis/lcgbank1t_20261210)。
3801 の出どころ (2026-12-11 に切り分け): HIGHSFIX 2 組目 (56f7d1301) と CONFBUMP=b (672ce4533) が別々に基準を取ったための重なり。根の 3 つを `=0` にした上で、
HIGHSFIX 2 組目の `ENOMOTO_T_DOMCOL_WORST_ABS`・`ENOMOTO_T_POLISH_NEED`・`ENOMOTO_T_MIP_ORIGCHK`・`ENOMOTO_T_MIP_INTNODE_BRANCH` を `=0` で 3829 (CONFBUMP の基準)、
`ENOMOTO_MIP_CONFBUMP=0` で 3621 (HIGHSFIX 2 組目の報告の数)、両方で 3615。HOTFIX4 (ビットで同じの直し) は関わらない。
2026-12-11: `ENOMOTO_MIP_ROOTLPP=twx` の既定化 (根の周りの既定化の続き、親の依頼・利用者の承認) で exp-1-500-5-5 (5 → 0)・qnet1 (5 → 4)・
mik-250-20-75-4 (6931 → 3801、merge した LCGBANK=pieqo6R の既定化の後では 6173 → 4171) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_ROOTLPP=0` を
引数で渡すと前の基準と全部一致する (analysis/rootdef_20261210)。
2026-12-11: `ENOMOTO_MIP_RLPPU=a` の既定化 (HEAD5 の依頼・利用者の判断「中立なら入れる」) で qnet1 のノード数が 4 → 1 に変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_RLPPU=0` を引数で渡すと前の基準と全部一致する
(analysis/rootlpp_20261209 10 節)。
2026-12-12: `ENOMOTO_MIP_LCGTKX` の既定化 (HEAD5 の依頼・利用者の判断) で mik-250-20-75-4 のノード数が 4171 → 3863 に変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_LCGTKX=0` を引数で渡すと前の基準と全部一致する
(analysis/worse_primal_20261211 7.6 節)。
2026-12-12: `ENOMOTO_MIP_ROOTRESTART2=me` の既定化 (HEAD5 の依頼・利用者の判断) で exp-1-500-5-5 (0 → 1)・qnet1 (1 → 24)・
mik-250-20-75-4 (4171 → 17211、merge した LCGTKX の既定化の後では 3863 → 20585) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
`ENOMOTO_MIP_ROOTRESTART2=0` を引数で渡すと前の基準 (LCGTKX の後) と全部一致する (analysis/prelcgeff_20261209)。
2026-12-12: `ENOMOTO_MIP_RCROW=re` の既定化 (HEAD5 の依頼・利用者の判断) で mik-250-20-75-4 のノード数が 20585 → 19437 に変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_RCROW=0` を引数で渡すと前の基準と全部一致する
(analysis/lcglprow_20261211)。
PRELCG の `H` を外す既定化 (analysis/noh_20261212) と合わせた版では markshare_4_0 も 365903 → 342452 に変わった (目的値 1 で同じ。
2 回解いて同じ) ので、もう一度書き直した。合わせた版でも `ENOMOTO_MIP_RCROW=0` なら mik 20585・markshare 365903 で前の基準と一致する。
2026-12-12: `ENOMOTO_MIP_PROPROW=s` の既定化と前処理の最後の疎化 (`ENOMOTO_MIP_SPARSIFY_LATE`) の片付け (HEAD5 の依頼・利用者の方針) で
qnet1 のノード数が 24 → 16 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。qnet1 では s も最後の疎化も
書き換える行が 0 本で、`PROPROW=0` でも 16。変わったのは最後の疎化を消したため: 疎化は等式ごとに `presolve_stop` を呼び、その中の
`cancel::poll_yield` が 1 スレッドの副の流れ (`HYBRID` の `e`) に時分けを渡していた。呼びが減って副の流れの進みが変わり、根の最初の部分 MIP
(クリークの辺 763 → 777) から道が分かれる。最後の疎化は消したので、前の基準に env で戻す口はない (analysis/proprow_20261212)。
2026-12-12: `ENOMOTO_MIP_PRBSIMPLE=fcn` の既定化 (PRELCG `P` の LCG のプロービングの簡素な形、HEAD5 の指示) で exp-1-500-5-5 のノード数が
1 → 0 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。PROPROW=s の既定化を merge する前の版では全部一致して
いて、合わせた版で変わった。`ENOMOTO_MIP_PRBSIMPLE=0` を引数で渡すと前の基準と全部一致する (analysis/worse_slow_20261212 の 4 節)。
2026-12-12: `ENOMOTO_MIP_LCGF=1` の既定化 (LCG の葉の LP の Farkas・双対値の証明の行、HEAD5 の依頼・利用者の承認) で mik-250-20-75-4 の
ノード数が 19437 → 20449 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_LCGF=0` を引数で渡すと
前の基準と全部一致する (analysis/sat40lcg_20261212 の 6 節)。
2026-12-13: 厳密な DSE 重みの計算の中の超疎の単位 BTRAN の手間の数えの直し (`ENOMOTO_DSE_UNIT_TICK`、既定で入、HEAD5 の依頼) で
mik-250-20-75-4 のノード数が 20449 → 22831 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。手間の数えが
変わり、手間で測る予算 (1 スレッドの時計) の配分が変わったもの。`ENOMOTO_DSE_UNIT_TICK=0` を引数で渡すと前の基準と全部一致する
(analysis/dseunit_20261213)。
2026-12-13: `ENOMOTO_MIP_CUTSEL_PROBE_SEPW` (カットの選びの比べの手間に分離の手間を入れる、数え漏れの直し。HEAD5 の依頼、analysis/worse_dual2_20261212 の 5 節)
で qnet1 のノード数が 16 → 28 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_CUTSEL_PROBE_SEPW=0` を
引数で渡すと前の基準と全部一致する。
2026-12-13 (2 回目): `ENOMOTO_MIP_CUTSEL_PROBE_SEPW` を「比べの時間の予算を手間の時計で見て止めるだけ」の形に直した (最初の形は berkel で選びが変わり
悪化した) ので、qnet1 のノード数が 28 → 16 に戻り、`ref_default.json` を書き直した。今の基準は `SEPW=0` でも全部一致する (この 6 問では止めが効かない)。
2026-12-13 (EARLYHEUR): `ENOMOTO_MIP_EARLYHEUR` の既定を `t` (trivial を根の LP の前に) にしても 6 問とも基準と一致した (道筋が変わらない)
ので、`ref_default.json` は書き直していない (analysis/earlyheur_20261213 7 節)。
2026-12-13 (LINMIR_TICK): LCG の c-MIR と線形の解析の遡りの手間を LCG の手間の時計に数える直し (`ENOMOTO_MIP_LINMIR_TICK`、既定で入、HEAD5 の依頼、
analysis/deadline_20261213 の 5 節) で mik-250-20-75-4 のノード数が 22831 → 20825 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を
書き直した (版 987a09429)。`ENOMOTO_MIP_LINMIR_TICK=0` を引数で渡すと前の基準と全部一致する。
2026-12-13 (2 回目): 4T の前処理の並列と PRGROW の既定化 (analysis/combo_20261213) では 6 問とも基準と一致したので、`ref_default.json` は書き直していない。
2026-12-13 (3 回目): `ENOMOTO_T_CUTSEL_HIGHS_MAXPAR` の既定 0.1 → 0.5 (par05、analysis/worse_dual2_20261212 の 18 節・22 節) で exp-1-500-5-5 のノード数が 0 → 1、
qnet1 のノード数が 16 → 56 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_T_CUTSEL_HIGHS_MAXPAR=0.1` を引数で渡すと
前の基準と全部一致する。
2026-12-14 (LATTICEK): `ENOMOTO_MIP_HNFPRE_LAT` の文字 `k` (markshare 型を目的値の水準ごとの格子点の列挙で解く層、HEAD5 の依頼・利用者の承認) の
既定化で markshare_4_0 のノード数が 342452 → 2815 に変わった (層の列挙のノード数。目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
markshare_4_0 は markshare 型そのもので、層が 0.005 秒で最適を示す。ほかの 5 問は型に当たらず一致。`ENOMOTO_MIP_HNFPRE_LAT=0` を引数で渡すと
前の基準と全部一致する (analysis/latticek_20261211)。
2026-12-14 (RR2_RESUME): `ENOMOTO_MIP_RR2_RESUME` の既定化 (早めの再スタートの判定 `m` でカットのループを抜けた後、終わりの判定が再スタートしないなら
ループに戻って最後まで回す。HEAD5 の依頼・利用者の決定、analysis/cutgap_20261213 の 6.7 節) で mik-250-20-75-4 のノード数が 20825 → 5745 に変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。mik-250-20-75-4 は `m` が 1 ラウンドでループを抜けて再スタートしない問題そのもの。
`ENOMOTO_MIP_RR2_RESUME=0` を引数で渡すと前の基準と全部一致する。
2026-12-14 (RR2_HEURRESUME): `ENOMOTO_MIP_RR2_HEURRESUME` の既定化 (根のヒューリスティクスの後の早めの再スタートを、終わりの判定が再スタートしないなら
立てず、残りのヒューリスティクスを飛ばさずに回す。HEAD5 の依頼・利用者の決定、analysis/cutgap_20261213 の 6.8 節) で qnet1 のノード数が 56 → 6、
mik-250-20-75-4 のノード数が 5745 → 11421 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。2 問とも根のヒューリスティクスの後で
早めの再スタートを決めて再スタートしなかった問題 (qnet1 は 4 回、mik は 1 回断る)。`ENOMOTO_MIP_RR2_HEURRESUME=0` を引数で渡すと前の基準と全部一致する。
2026-12-14 (ALNSARM): `ENOMOTO_MIP_ALNS_ARMS` の既定化 (ALNS-CP に近傍 crossover・dins を足し、試しの段を腕ごとに 1 回ずつの巡回にする。
HEAD5 の依頼・利用者の決定、analysis/alnsarm_20261213 の 4 節) で mik-250-20-75-4 のノード数が 11421 → 8713 に変わった (目的値は同じ。
2 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_ALNS_ARMS=0` を引数で渡すと前の基準と全部一致する。
2026-12-20 (3 つの既定化、利用者の判断・HEAD5 の依頼、analysis/default3_20261220): `ENOMOTO_MIP_ALNS_ARMS` の既定を `cdp` → `0`、
`ENOMOTO_MIP_LCGBANK_FIX` の既定を `ac` → `abc`、`ENOMOTO_MIP_OBJRAT` を既定で入にした。mik-250-20-75-4 のノード数が 8713 → 6101 に変わった
(目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。別々に戻すと ALNS_ARMS だけ `0` で 5893、
LCGBANK_FIX の `b` だけで 8765、OBJRAT はこの 6 問の道筋を変えない。`ENOMOTO_MIP_ALNS_ARMS=cdp ENOMOTO_MIP_LCGBANK_FIX=ac` を引数で渡すと
前の基準と全部一致する。
2026-12-21 (A+B、利用者の承認・HEAD5 の依頼、analysis/slow_coll_20261219/neos-1324574.md): `ENOMOTO_MIP_DEPDROP` の既定を `s` → `sa`
(従属な等式を対称性の検出の後に消す)、`ENOMOTO_MIP_SYM_OF_ORBIT_AUTO` を既定で入にした。qnet1 のノード数が 6 → 7 に変わった (目的値は同じ。
2 回解いて同じ) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。変えたのは DEPDROP の `sa` だけ (qnet1 は対称性がなく、従属な等式 24 本を
消す位置が ROWDOM・成分分けの後ろに移る。SYM_OF_ORBIT_AUTO=0 だけでは 7 のまま、DEPDROP=s だけで 6 に戻る)。
`ENOMOTO_MIP_DEPDROP=s ENOMOTO_MIP_SYM_OF_ORBIT_AUTO=0` を引数で渡すと前の基準と全部一致する。
2026-12-21 (TREEROWS、利用者の承認・HEAD5 の依頼、analysis/slow_coll_20261219/k16x240b.md 6 節): `ENOMOTO_MIP_TREEROWS` の既定を `abc` に
した (木のカットの行の上限、プールの上限と年齢)。mik-250-20-75-4 のノード数が 6101 → 7341 に変わった (目的値は同じ。2 回解いて同じ) ので、
`ref_default.json` を書き直した。ほかの 5 問は一致。木の LP の行を変える形なので、木に入る問題の道筋は変わる。`ENOMOTO_MIP_TREEROWS=0` を
引数で渡すと前の基準と全部一致する。
2026-12-22 (3 件、利用者の承認・HEAD5 の依頼): `ENOMOTO_MIP_ROWKEEP` を既定で入 (analysis/rowkeep_20261222、付けていないときの `ENOMOTO_MIP_TREEROWS` は
`bc`)、`ENOMOTO_MIP_DET1T` の既定を `onilkWP` → `onilkWPFG` (analysis/det1tfg_20261222)、`ENOMOTO_MIP_CLAUSELEN` を 1 スレッドだけ既定で `lt`
(analysis/clauselen_20261211) にした。mik-250-20-75-4 のノード数が 7341 → 6757 に変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を
書き直した。ほかの 5 問は一致。内訳: ROWKEEP だけで 5667、ROWKEEP + CLAUSELEN で 6757、DET1T の `F`・`G` はこの 6 問の道筋を変えない
(`ENOMOTO_MIP_ROWKEEP=0` だけ渡すと 7341、`ENOMOTO_MIP_DET1T=onilkWP` だけ渡すと 6757、`ENOMOTO_MIP_CLAUSELEN=0` だけ渡すと 5667)。
`ENOMOTO_MIP_ROWKEEP=0 ENOMOTO_MIP_DET1T=onilkWP ENOMOTO_MIP_CLAUSELEN=0` を引数で渡すと前の基準と全部一致する。
2026-12-23 (利用者の了承・HEAD5 の依頼、analysis/dynparam_20261223/objprobe.md の 8・9 節): カットのループの中の OBJPROBE (被約費用の固定) の門
`ENOMOTO_T_MIP_OBJPROBE_GAP` 0.1 と見切り `ENOMOTO_T_MIP_OBJPROBE_P_STREAK` 3 を既定の道から外した (毎ラウンド回す)。qnet1 (7 → 19)・mik-250-20-75-4
(6757 → 8933) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。ほかの 4 問は一致。
`ENOMOTO_MIP_OBJPROBE_GATE=1` を引数で渡すと前の基準 (7・6757) と全部一致する。
2026-12-23 (2 回目、利用者の了承・HEAD5 の依頼、analysis/dynparam_20261223/sbiter.md の 6 節): `ENOMOTO_MIP_SBCAPLB` を既定で入にした (反復の上限で止まった
強分枝の子の値を、止めた時点の双対からの安全な下界にする)。mik-250-20-75-4 (8933 → 7039) のノード数が変わった (目的値は同じ。2 回解いて同じ。
この問題は強分枝の子が上限に当たる 28 問の 1 つ) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。
`ENOMOTO_MIP_SBCAPLB=0` を引数で渡すと前の基準 (8933) と全部一致する。
2026-12-23 (3 回目、利用者の了承・HEAD5 の依頼、analysis/rr2_20261223 の 7 節): `ENOMOTO_MIP_RR2FIX` を既定 `WS` にした (ROOTRESTART2 の根の判定の直し)。
mik-250-20-75-4 (7039 → 10283) のノード数が変わった (目的値は同じ。2 回解いて同じ。P58 1T の WS の腕と同じノード数) ので、`ref_default.json` を書き直した。
ほかの 5 問は一致。`ENOMOTO_MIP_RR2FIX=0` を引数で渡すと前の基準 (7039) と全部一致する。
2026-12-23 (4 回目、利用者の了承・HEAD5 の依頼、analysis/dynparam_20261223/strongbr.md の 5・6 節): `ENOMOTO_MIP_PLSB` の既定を `gxu` → `0` にした
(強分枝の打ち切りを木の模型の PLSB でなく従来の lookahead にする)。RR2FIX=WS の後の基準から qnet1 (19 → 15)・mik-250-20-75-4 (10283 → 11023) の
ノード数が変わった (目的値は同じ。2 回解いて同じ。2 問とも PLSB が従来と違う判定をしていた問題。RR2FIX の前の先端では 19 → 15・7039 → 5483)
ので、`ref_default.json` を書き直した。ほかの 4 問は一致。`ENOMOTO_MIP_PLSB=gxu` を引数で渡すと前の基準 (19・10283) と全部一致する。
2026-12-24 (利用者の承認・HEAD5 の依頼、analysis/rr2_20261223 の 9.6・9.7 節): `ENOMOTO_MIP_RR2FIX` の既定を `WS` → `WShb` にした (最初の根の
再スタートの判定の w の下限から、根の発見法と裏のカットの待ちの手間を除く)。mik-250-20-75-4 (11023 → 5483) のノード数が変わった (目的値は同じ。
2 回解いて同じ。RR2FIX=0 と同じノード数) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。`ENOMOTO_MIP_RR2FIX=WS` を引数で渡すと前の基準 (11023) と全部一致する。
2026-12-24 (2 回目、利用者の承認・HEAD5 の依頼、analysis/dynparam_20261223/sweep_pre2.md): 前処理と解探しの決め打ちの値を減らす束 (`FIXPOINT_RELTOL` 1e-3 → 1e-9・
`ENOMOTO_MIP_TREERR=os`・`ENOMOTO_MIP_SCIPGATE=os`・shift-and-propagate の後戻りの上限なし) を既定にした。mik-250-20-75-4 (5483 → 4727) のノード数が変わった
(目的値は同じ。何度解いても同じ) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。`ENOMOTO_T_FIXPOINT_RELTOL=1e-3 ENOMOTO_MIP_TREERR=0 ENOMOTO_MIP_SCIPGATE=0
ENOMOTO_T_MIP_SHIFTPROP_BACKTRACKS=20` を引数で渡すと前の基準 (5483) と全部一致する。
2026-12-24 (3 回目、利用者の承認・HEAD5 の依頼、analysis/dynparam_20261223/removable_b5.md の 11・12 節): `ENOMOTO_MIP_RMB5` を既定 `wtbsgcqe` にした
(分枝の決め打ちの値 8 つをなくす束)。qnet1 (15 → 4)・mik-250-20-75-4 (4727 → 6579) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、
`ref_default.json` を書き直した。ほかの 4 問は一致。`ENOMOTO_MIP_RMB5=0` を引数で渡すと前の基準 (15・4727) と全部一致する。
2026-12-24 (利用者の承認「固定列の除去を既定化」・HEAD5 の依頼、analysis/subcompact_20261224): `ENOMOTO_MIP_SUBCOMPACT` を既定にした (サブ MIP から固定された
列を取り除いてから解く)。mik-250-20-75-4 (6579 → 5669) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
ほかの 5 問は一致。`ENOMOTO_MIP_SUBCOMPACT=0` を引数で渡すと前の基準 (6579) と全部一致する。
2026-12-24 (利用者の承認「既定化」2026-12-25・HEAD5 の依頼、analysis/dynparam_20261223/remove_cuts.md の 3 節): `ENOMOTO_MIP_RMCUT` を既定にした (カットの
決め打ちの値 11 個をなくす束)。mik-250-20-75-4 (5669 → 5295) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
ほかの 5 問は一致。`ENOMOTO_MIP_RMCUT=0` を引数で渡すと前の基準 (5669) と全部一致する。
2026-12-25: `ENOMOTO_MIP_PENTIER=p` の既定化でも 6 問とも基準と一致したので、`ref_default.json` は書き直していない (analysis/pentier_20261224 9 節)。
2026-12-25: `ENOMOTO_MIP_CUTINF`・`ENOMOTO_MIP_INFCHK_NOHEUR` の既定化でも 6 問とも基準と一致したので、`ref_default.json` は書き直していない (analysis/infeas_20261224 10 節)。
2026-12-25: `ENOMOTO_MIP_PAIRROW=1` の既定化でも 6 問とも基準と一致した (6 問で足す組がない) ので、`ref_default.json` は書き直していない
(analysis/pairrow_20261225 5 節)。
2026-12-25 (利用者の承認「2件とも既定化」・HEAD5 の依頼、analysis/removeC_20261224): `ENOMOTO_MIP_NOCONST` の束 b6・b7 を既定にした (前処理・解探しの決め打ちの
値を 20 個なくす)。mik-250-20-75-4 (5295 → 4893) のノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。
ほかの 5 問は一致。`ENOMOTO_MIP_NOCONST=0,b1,b2` を引数で渡すと、既定化の直前の先端と同じになる (mik-250-20-75-4 5295、exp-1-500-5-5 0)。
exp-1-500-5-5 の 0 は前の基準 (1) と違うが、これは束の前から先端にあったずれ (README 4.16 節)。束を入れると 1 になる。
2026-12-26 (利用者の承認「既定化」・HEAD5 の依頼、analysis/noconst_20261224): `ENOMOTO_MIP_NOCONST` の束 b3・b4・b9 を既定にした (前処理・解探しの決め打ちの
値を 13 個なくす)。6 問とも基準と一致した (2 回解いて同じ) ので、`ref_default.json` は書き直していない。13 個だけを戻すのは `ENOMOTO_MIP_NOCONST=0,b1,b2,b6,b7`。
上の 20 個だけを戻す指定は `0,b1,b2` から `0,b1,b2,b3,b4,b9` に変わる。
2026-12-26 (利用者の承認「既定化」、analysis/comp07_20261225): `ENOMOTO_MIP_TAINTANA` を既定にした。mik-250-20-75-4 (4893 → 6327) のノード数が
変わった (目的値は同じ) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。`ENOMOTO_MIP_TAINTANA=0` で前の基準 (4893) と一致する。
2026-12-28 (利用者の承認・HEAD5 の依頼、analysis/acfix_20261226): `ENOMOTO_MIP_RMB5` の既定から `t` を外した (`wtbsgcqe` → `wbsgcqe`)。mik-250-20-75-4 (6327 → 5849) の
ノード数が変わった (目的値は同じ。3 回解いて同じ) ので、`ref_default.json` を書き直した。`ENOMOTO_MIP_RMB5=wtbsgcqe` を引数で渡すと前の基準と全部一致する。
2026-12-28 (利用者の承認・HEAD5 の依頼、analysis/finaldrop_20261226): `ENOMOTO_MIP_FINALDROP` を既定にした (前処理の終わりに固定列を取り除いてから解く)。qnet1 (4 → 12)・
mik-250-20-75-4 (5849 → 5081) のノード数が変わった (目的値は同じ。3 回解いて同じ) ので、`ref_default.json` を書き直した。ほかの 4 問は一致。
`ENOMOTO_MIP_FINALDROP=0` を引数で渡すと前の基準と全部一致する。
2026-12-28 (利用者の承認・HEAD5 の依頼、analysis/crosssolve_20261227): `ENOMOTO_MIP_DET1T` の既定に `Q` を足した (1 スレッドの壁時計の判断 4 か所を手間に)。qnet1 (12 → 5) の
ノード数が変わった (目的値は同じ。2 回解いて同じ) ので、`ref_default.json` を書き直した。ほかの 5 問は一致。`ENOMOTO_MIP_DET1T=onilkWPFGRJ` を引数で渡すと前の基準と全部一致する。
2026-12-28 (利用者の承認「5個とも既定化」・HEAD5 の依頼、analysis/noconst_20261224 の 6.23・6.24 節): 決め打ちの値を 5 個消した (`EQPROP_ROUNDS`・`GAP1_PROBE_ROUNDS`・
`GAP1_PROBE_ITERMULT`・`DENSE_DENSITY_THRESHOLD`・`LIT_EXPLAIN_BUDGET`)。6 問とも基準と一致した (2 回解いて同じ) ので、`ref_default.json` は書き直していない。
古い値へ戻す札は残していない。
2026-12-29: 測る版の .so の場所を標準エラーに出し、src より古ければ注意を出す。相対の PYTHONPATH も呼んだ側の絶対パスに直す (前は `PYTHONPATH=python` で別の作業木から
呼ぶと、この台本のある作業木の古い .so を測った。qnet1 4・mik 6327 の「台による違い」の正体、analysis/rootbd_20261228)。
2026-12-29 (利用者の承認・HEAD5 の依頼、analysis/bound18_20261229 の 3.8 節): `ENOMOTO_MIP_VALLINK=eq` (等式 2 組を値ごとの行に分ける) を既定にした。6 問とも基準と一致した
(当てはまる行がない) ので、`ref_default.json` は書き直していない。
2027-01-01: `ENOMOTO_MIP_CONGFIX=1` の既定化では 6 問とも基準と一致した (道筋が変わらない) ので、`ref_default.json` は書き直していない
(analysis/congfix_20270101 10 節)。
"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OLD = "--old" in sys.argv
SAVE = "--save" in sys.argv
REF = {}
for l in open(D.parent / "losses_20261123" / "res_pgocheck.jsonl"):
    r = json.loads(l)
    if r["ver"] == "lto_v3" and r["rep"] == 0:
        REF[r["problem"]] = r["result"]
if not OLD and (D / "ref_default.json").exists():
    REF = {p: v for p, v in json.loads((D / "ref_default.json").read_text())["results"].items()}
extra = dict(a.split("=", 1) for a in sys.argv[1:] if not a.startswith("--"))
dropped = sorted(k for k in os.environ if k.startswith("ENOMOTO_"))
if dropped:
    print("check_default: 環境変数 " + " ".join(f"{k}={os.environ[k]}" for k in dropped) + " は無視した。設定は引数で渡すこと"
          + " (例: python check_default.py ENOMOTO_LU_REFAC_BAL=0)", file=sys.stderr, flush=True)
# 子は WT で走るので、相対の PYTHONPATH (`PYTHONPATH=python`) は呼んだ側ではなく WT の python を指してしまう。呼んだ側から見た絶対パスに直す
if os.environ.get("PYTHONPATH"):
    os.environ["PYTHONPATH"] = os.pathsep.join(os.path.abspath(q) for q in os.environ["PYTHONPATH"].split(os.pathsep) if q)
so = Path(subprocess.run([sys.executable, "-c", "import enomoto_solver._core as c; print(c.__file__)"], cwd=WT, stdout=subprocess.PIPE, text=True, check=True).stdout.strip())
newer = [q for q in (so.parents[2] / "src").rglob("*.rs") if q.stat().st_mtime > so.stat().st_mtime] if len(so.parents) > 2 else []
print(f"check_default: 測る版 {so}" + (f" — 注意: src の {len(newer)} 個のファイルより古い (ビルドし直していない疑い)" if newer else ""), file=sys.stderr, flush=True)
got = {}
bad = []
for p, ref in REF.items():
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", **extra})
    out = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "200", "--threads", "1"],
                         cwd=WT, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout
    res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    got[p] = {k: res[k] for k in ("status", "nodes", "objective")}
    ok = res["status"] == ref["status"] and res["nodes"] == ref["nodes"] and abs((res["objective"] or 0) - (ref["objective"] or 0)) <= 1e-6 * max(1, abs(ref["objective"] or 0))
    print(f"{p}: {res['status']} ノード {res['nodes']} 目的値 {res['objective']} ({res['time']:.1f} 秒) / 基準 {ref['status']} {ref['nodes']} {ref['objective']} → {'一致' if ok else '違う'}", flush=True)
    if not ok: bad.append(p)
print("全部一致 (既定の道筋は基準と同じ)" if not bad else f"違う問題: {bad}")
if SAVE:
    (D / "ref_default.json").write_text(json.dumps({"note": "既定の 1 スレッド・種 1 の結果 (最後の書き直しは check_default.py の説明の最後の日付)。check_default.py --save で作った", "results": got}, ensure_ascii=False, indent=1) + "\n")
    print("ref_default.json に書いた")
