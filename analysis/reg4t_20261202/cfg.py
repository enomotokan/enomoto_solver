"""reg4t (4T で今の既定が PyPI 0.2.1 より解けた数で 4 少ない原因、親の依頼) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (rel240 と同じ venv `<WT>/.v021env`、wheel は枝 wheels-v021 のもの)。
- def: rel240 の固定した版 (de61ce3414) の既定 (この機械での pip install -e . の作り)。
- dist: def と同じ src・既定を、配る作り (LTO + PGO + dual) の wheel で (`<WT>/.distenv`)。
- 手順 2: def から、0.2.1 の後に既定になった部品を 1 つずつ外す (`=0`、env_def! では「以前の形」)。名前は off-<外すもの>_tN。
  0.2.1 (74c9e6092) は 0.2.0 + 誤答の直しで、src は枝の 11-27 19:50 (f01bba2d2) まで。その後の既定化は
  analysis/cut1t_20261129/cfg.py の OFF (11-27 以降、1T の切り分け) と、それより後の既定化のコミット (git log 74c9e6092..de61ce3414) から拾う。"""
OFF = {
    # cut1t の OFF (11-27〜11-29)
    "enum":     {"ENOMOTO_MIP_ENUM_ADAPT": "0"},
    "enumz":    {"ENOMOTO_MIP_ENUM_ADAPT": "1st", "ENOMOTO_MIP_ROWCLEAN": "0"},
    "nra":      {"ENOMOTO_MIP_NODEROWS_ADAPT": "0", "ENOMOTO_MIP_NRA_SHARE": "0", "ENOMOTO_MIP_NRA_K2Y": "0"},
    "pregd":    {"ENOMOTO_MIP_PREGD": "0"},
    "btran":    {"ENOMOTO_LU_BTRAN_OUT": "0"},
    "polish":   {"ENOMOTO_MIP_POLISH_PRESOLVE": "0", "ENOMOTO_MIP_OVERRUN240": "0", "ENOMOTO_MIP_POLISH_BG": "0",
                 "ENOMOTO_MIP_POLISH_IPM": "0", "ENOMOTO_MIP_POLISH_REUSE": "0", "ENOMOTO_MIP_OVERRUN_DL": "0"},
    "treeeff":  {"ENOMOTO_MIP_TREEEFF": "rpsh"},
    "restore":  {"ENOMOTO_MIP_RESTORE_MAP": "0", "ENOMOTO_MIP_HL2_D2": "0"},
    "st3m":     {"ENOMOTO_MIP_FP_STAGE3": "0", "ENOMOTO_MIP_FP_STAGE3_LS": "0"},
    "rstloose": {"ENOMOTO_MIP_RSTLOOSE": "0"},
    "dualeq":   {"ENOMOTO_MIP_DUALEQ": "0"},
    "prrtight": {"ENOMOTO_MIP_PRR_TIGHT": "0"},
    "refacbal": {"ENOMOTO_LU_REFAC_BAL": "0"},
    "alns":     {"ENOMOTO_MIP_ALNS": "0"},
    # 11-28 以降 (cut1t の後、または 1T では効かないので cut1t に入れなかったもの)
    "par4role": {"ENOMOTO_MIP_PAR4ROLE": "0"},                    # 44186c821 (4T だけ)
    "degen":    {"ENOMOTO_MIP_DEGEN_BRANCH": "0"},                # c28e8a3f8
    "hang":     {"ENOMOTO_MIP_REFAC_DEADLINE": "0", "ENOMOTO_MIP_MEMGUARD": "0", "ENOMOTO_MIP_DL_SLOW": "0",
                 "ENOMOTO_IPM_ORDER_BUSY": "0", "ENOMOTO_IPM_ORDER_DETACH": "0", "ENOMOTO_MIP_IPM_HEUR_GDL": "0",
                 "ENOMOTO_T_MIP_TAB_MEMCAP": "0"},                # 止まらない・OOM の直し (analysis/hang_20261129)
    "mcf":      {"ENOMOTO_MIP_MCF_REPAIR": "0"},                  # cd1756120
    "comp":     {"ENOMOTO_MIP_COMPSPLIT": "0"},                   # 4ec060ec7
    "forceq":   {"ENOMOTO_MIP_FORCEQ_INT": "0"},                  # b974846a1
    "scale":    {"ENOMOTO_MIP_ROOTLP_SCALE_RACE": "0"},           # 264f6d60c (4T の側)
    "dlstrict": {"ENOMOTO_MIP_DLSTRICT": "0"},                    # ae0653ea5
}
CFGS = {"v021_t1": {}, "v021_t4": {}, "def_t1": {}, "def_t4": {}}
# 作りの差 (親の依頼): dist は def と同じ src・同じ既定を、配る作り (scripts/build_dist_wheel.sh、LTO + PGO + dual) の wheel で解く (run.py が <WT>/.distenv を使う)
CFGS.update({"dist_t1": {}, "dist_t4": {}})
for t in ("t1", "t4"):
    CFGS.update({f"off-{k}_{t}": v for k, v in OFF.items()})
# 手順 2 は配る作りで回す (README §4): 名前は dist-off-<外すもの>_tN (頭が dist なので run.py が .distenv で解く)
for t in ("t1", "t4"):
    CFGS.update({f"dist-off-{k}_{t}": v for k, v in OFF.items()})
# enumz (ENUM_ADAPT の z と ROWCLEAN) を 2 つに分ける (puriri の locks の固定率 0.89 → 0.65、README §6)
for t in ("t1", "t4"):
    CFGS[f"dist-off-z_{t}"] = {"ENOMOTO_MIP_ENUM_ADAPT": "1st"}
    CFGS[f"dist-off-rowclean_{t}"] = {"ENOMOTO_MIP_ROWCLEAN": "0"}
# hang (止まらない・OOM の直し 7 つ) を 1 つずつに分ける (square47 4T で hang を外すと根の LP が 216 秒で終わり 16 を出した、README §6)
for t in ("t1", "t4"):
    for n in ("ENOMOTO_MIP_REFAC_DEADLINE", "ENOMOTO_MIP_MEMGUARD", "ENOMOTO_MIP_DL_SLOW", "ENOMOTO_IPM_ORDER_BUSY", "ENOMOTO_IPM_ORDER_DETACH",
              "ENOMOTO_MIP_IPM_HEUR_GDL", "ENOMOTO_T_MIP_TAB_MEMCAP"):
        CFGS[f"dist-off-h{n.split('_', 2)[2].lower()}_{t}"] = {n: "0"}
# 試作 ENOMOTO_MIP_MEMGUARD_PRE (README §7): 計測の worktree /home/user/es_mg (c68fcae30) の .distenv で解く。mg0 は試作なし (比べの元)
for t in ("t1", "t4"):
    CFGS[f"dist-mg0_{t}"] = {}
    CFGS[f"dist-mgs_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "s"}
    CFGS[f"dist-mgsr_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sr"}
# bohle は先端の既定 (DEPDROP=s を含む cand4) では試作のあるなしにかかわらず約 135 秒で -9 (OOM) になるので、DEPDROP=0 でそろえて見張りを比べる
for t in ("t1", "t4"):
    CFGS[f"dist-mg0dd_{t}"] = {"ENOMOTO_MIP_DEPDROP": "0"}
    CFGS[f"dist-mgsrdd_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sr", "ENOMOTO_MIP_DEPDROP": "0"}
# bohle の OOM の元を cand4 の残り 3 つ (ROWDOM・GFRST・VB_RELAX) で切り分ける (DEPDROP=0 でも落ちたため)
for t in ("t1", "t4"):
    for n in ("ROWDOM", "GFRST", "VB_RELAX"):
        CFGS[f"dist-mg0no{n.lower()}_{t}"] = {f"ENOMOTO_MIP_{n}": "0"}
for t in ("t1", "t4"):
    CFGS[f"dist-mgsrnorowdom_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sr", "ENOMOTO_MIP_ROWDOM": "0"}
for t in ("t1", "t4"):
    CFGS[f"dist-mgsnorowdom_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "s", "ENOMOTO_MIP_ROWDOM": "0"}
    CFGS[f"dist-mgrnorowdom_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "r", "ENOMOTO_MIP_ROWDOM": "0"}
# MEMGUARD_PRE の 2 回目 (a・b・c、r はやめた。README §7): 計測の worktree /home/user/es_mg (b1c737e08)
for t in ("t1", "t4"):
    CFGS[f"dist-mgsabc_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sabc"}
    CFGS[f"dist-mgsabcnorowdom_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sabc", "ENOMOTO_MIP_ROWDOM": "0"}
    CFGS[f"dist-mgsbc_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sbc"}
for t in ("t1", "t4"):
    for v in ("sab", "sc", "s"):
        CFGS[f"dist-mg{v}norowdom2_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": v, "ENOMOTO_MIP_ROWDOM": "0"}
# MEMGUARD_PRE の 3 回目 (sabx: 取り置きは始めに取ったまま、同時実行の写しだけ取り置きの外で、実測の確かめを必ず通す。README §7)
# 計測の worktree /home/user/es_mg (520595ca2、HNG2 の直しなどを含む先端)。ROWDOM は先端の既定のまま
for t in ("t1", "t4"):
    CFGS[f"dist-mgsabx_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sabx"}
# MEMGUARD_PRE の 4 回目 (sabxy、/home/user/es_mg 90f6623f5)
for t in ("t1", "t4"):
    CFGS[f"dist-mgsabxy_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "sabxy"}
# MEMGUARD_PRE の q (同時実行の写しを持てなければ G5SEQ の順に落とす、/home/user/es_mg a1c2783be = 90f6623f5 + q、README §9)。mg0q は同じ作りの試作なし
for t in ("t1", "t4"):
    CFGS[f"dist-mgq_{t}"] = {"ENOMOTO_MIP_MEMGUARD_PRE": "q"}
    CFGS[f"dist-mg0q_{t}"] = {}
