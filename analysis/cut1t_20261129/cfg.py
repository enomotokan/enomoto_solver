"""1 スレッドで解けた数が減った原因の切り分け (analysis/cut1t_20261129) の設定。名前の頭が old なら旧い版 (cd10d12f7) の venv、ほかは新しい版の venv で解く。
- 第 1 段: old_t1 (旧い既定) と new_t1 (新しい既定)。
- 第 2 段: new_t1 から 11-27 以降に既定になったものを 1 つずつ外す (`=0`・`off`、env_def! では「以前の形」)。名前は new-<外すもの>_t1。
  どれが 11-27 以降か: cd10d12f7 と新しい版の src の env_def! の既定を突き合わせた差 (README 1 節) と docs/improvement_history.md の 11-27〜11-29。"""
OFF = {
    "enum":     {"ENOMOTO_MIP_ENUM_ADAPT": "0"},                                             # ENUM_ADAPT (1st → 1stz) を全部外す
    "enumz":    {"ENOMOTO_MIP_ENUM_ADAPT": "1st", "ENOMOTO_MIP_ROWCLEAN": "0"},              # 1stz の z と ROWCLEAN (11-28 の後の分)
    "nra":      {"ENOMOTO_MIP_NODEROWS_ADAPT": "0", "ENOMOTO_MIP_NRA_SHARE": "0"},
    "pregd":    {"ENOMOTO_MIP_PREGD": "0"},
    "btran":    {"ENOMOTO_LU_BTRAN_OUT": "0"},
    "polish":   {"ENOMOTO_MIP_POLISH_PRESOLVE": "0", "ENOMOTO_MIP_OVERRUN240": "0", "ENOMOTO_MIP_POLISH_BG": "0",
                 "ENOMOTO_MIP_POLISH_IPM": "0", "ENOMOTO_MIP_POLISH_REUSE": "0"},
    "treeeff":  {"ENOMOTO_MIP_TREEEFF": "rpsh"},                                             # g だけ外す
    "restore":  {"ENOMOTO_MIP_RESTORE_MAP": "0", "ENOMOTO_MIP_HL2_D2": "0"},
    "st3m":     {"ENOMOTO_MIP_FP_STAGE3": "0", "ENOMOTO_MIP_FP_STAGE3_LS": "0"},
    "rstloose": {"ENOMOTO_MIP_RSTLOOSE": "0"},
    "dualeq":   {"ENOMOTO_MIP_DUALEQ": "0"},
    "prrtight": {"ENOMOTO_MIP_PRR_TIGHT": "0"},
    "refacbal": {"ENOMOTO_LU_REFAC_BAL": "0"},
    "alns":     {"ENOMOTO_MIP_ALNS": "0"},
}
CFGS = {"old_t1": {}, "new_t1": {}}
CFGS["new-def_t1"] = {}   # 段 2 の比べの元 (段 1 の new_t1 と同じ設定。分担の行が段 1 と混ざらないよう名を分ける)
CFGS.update({f"new-{k}_t1": v for k, v in OFF.items()})
