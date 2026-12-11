"""candp (既定の候補をまとめて P で測る、段階 1) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
BUILD: 全分担をこのコミットの src でビルドして回す (run.py が src の差を確かめる)。
値の出どころ (README の節・確かめた人) は README.md の 1 節の表。
- def: BUILD の既定 (環境変数なし)。
- 候補 (CANDS) は def に 1 つずつ足した形。all は全部を足した形 (値の食い違いはない: hyb と rtc の NODEROLE は同じ rtc)。"""
BUILD = "a6a422890b9966d76760852021786dbe1a08c48d"
WPROD = {"ENOMOTO_MIP_WPROD": "1"}                                   # 1. survey_20261202 (min^0.4·max^0.6 の並び)
RTC = {"ENOMOTO_MIP_NODEROLE": "rtc"}                                # 2. cpsatab_20261202 6 節
HYB = {"ENOMOTO_MIP_HYBRID": "elrapgt", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "s"}  # 3. hybrid 22・25 節 (GU3W)。LCGX=e は入れない (Gm3w)
LCG1 = {"ENOMOTO_MIP_LCG1": "oir"}                                   # 4. lcg_20261202 1・3 節
PRE = {"ENOMOTO_MIP_PREMARG": "rdg", "ENOMOTO_MIP_FACEEFF": "1"}     # 5. longpre_20261202 3.1・4.1 節
RCMIX = {"ENOMOTO_MIP_ROOTCAP_SMOOTH": "1", "ENOMOTO_MIP_MIXSLICE": "1"}  # 6. hybrid 12・13 節 (GU3W)
DNG = {"ENOMOTO_MIP_DIVENOGOOD": "1"}                                # 7. divenogood_20261202
LSB = {"ENOMOTO_MIP_LSBOOST": "dgknv"}                               # 8. lsboost_20261202 (d・g・kn と v)
DOM = {"ENOMOTO_MIP_DOMCOL_ALL": "rn", "ENOMOTO_MIP_PROBE_EQUIV_ALL": "1"}  # 9. cpsatpre_20261202
CAND4 = {"ENOMOTO_MIP_DEPDROP": "s", "ENOMOTO_MIP_ROWDOM": "1", "ENOMOTO_MIP_GFRST": "1", "ENOMOTO_MIP_VB_RELAX": "1"}  # 10. rel240 の cand (FinV)
CANDS = {"wprod": WPROD, "rtc": RTC, "hyb": HYB, "lcg1": LCG1, "pre": PRE, "rcmix": RCMIX, "dng": DNG, "lsb": LSB, "dom": DOM, "cand4": CAND4}
ALL = {}
for _e in CANDS.values():
    for _k, _v in _e.items():
        assert ALL.get(_k, _v) == _v, f"{_k} の値が食い違う"
        ALL[_k] = _v
CANDS["all"] = ALL
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    for name, env in CANDS.items():
        CFGS[f"{name}_{th}"] = dict(env)
PLAN = list(CFGS)
