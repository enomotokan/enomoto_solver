"""candp2 (次の既定の候補をまとめて P で測る) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
BUILD: 全分担をこのコミットの src でビルドして回す (run.py が src の差を確かめる)。計測を始める前に、その時の先端に決め直す。
値の出どころ (README の節・確かめた人) は README.md の 1 節の表。
- def: BUILD の既定 (環境変数なし)。時間の越えの直し (DEPEQ・前処理の各段・LCG の伝播の止め) は既定に入っているので def に含まれる。
- 候補 (CANDS) は def に 1 つずつ足した形。all は全部を足した形。
- 片方のスレッドの数でしか道筋が変わらない候補は、そのスレッドの数だけで回す (ONLY)。
  ALNS_TREE0・G5SEQ_SCALE_CAP は 1T だけ (JJTM)、WAITPRUNE は 4T だけ (H7if、1T では何もしない)。
- HYBRID 一式 combo7 (GU3W) と VBCLQ=eg は候補の腕に入れる (親の決定)。all は combo7 なし、allc7 は combo7 あり。
- BUILD は HJZ2 の 1a607e6e13 (HYBRID の未引きの腕を乱数で選ぶ)・7bc64dbec (成分分解の記録の直し)・ea1154bdb1 (H7if の単体テストの直し)・c1326d674 (LCGPASS)・2171e67c3 (時間の上限の越えの直し 3 つ、GU3W 41 節)・9fd6e0f74 (SMS=p・WPROD の既定化)・0b359d990 (ROWDOM のメモリと止め方の直し、NG9V、rowdom_mem_20261203)・8865fe97d (HYBRID の u と w の直し、combo7hw、Gm3w) 以降。
- CUTMARG は入れない (親の決定、P の下見で =1・=t とも既定より遅い)。"""
BUILD = "9cda9cdc8"  # 2026-12-04 00:40 UTC ごろの先端 (src は 1b4064a38 と同じ)。check_default 全部一致 (mik 4129・markshare 423181・qnet1 10)
OBJSTEP = {"ENOMOTO_MIP_OBJSTEP_DEC": "1", "ENOMOTO_MIP_OBJINT": "hfcldr"}  # H7if、deep_triptim1_20261203 5・5.4・8 節 (親の決定: d・r も入れる、p は入れない)
WAITPRUNE = {"ENOMOTO_MIP_WAITPRUNE": "1"}                               # H7if、deep_triptim1_20261203 6 節 (4T だけ)
GAP1UW = {"ENOMOTO_MIP_GAP1": "uw"}                                      # JJTM、deep_chromatic_20261203 5 節 (既定 u に w を足す)
TREE0 = {"ENOMOTO_MIP_ALNS_TREE0": "1"}                                  # JJTM、同 6.2 節 (1T だけ)
SUBFIXS = {"ENOMOTO_MIP_SUBFIX_SAME": "1"}                               # JJTM、同 7 節
SCAP = {"ENOMOTO_MIP_G5SEQ_SCALE_CAP": "1"}                              # JJTM、同 3 節 (1T だけ、係数 C=0.1 は入れない)
RHBSUB = {"ENOMOTO_MIP_RHBUDGET_SUB": "1"}                               # GATE、deep_puriri_20261203 4 節
VBCLQ = {"ENOMOTO_MIP_VBCLQ": "eg"}                                      # GU3W、hybrid_20261202 36 節 (4ad6d3989)
LSBO = {"ENOMOTO_MIP_LSBOOST": "o"}                                      # EwwjY、lsboost_20261202 11 節
COMPF = {"ENOMOTO_MIP_COMPSPLIT": "1f"}                                  # GU3W、hybrid_20261202 40 節 (既定 1 に f。p は足さない)
CANDS = {"objstep": OBJSTEP, "waitprune": WAITPRUNE, "gap1uw": GAP1UW, "tree0": TREE0, "subfixs": SUBFIXS, "scap": SCAP,
         "rhbsub": RHBSUB, "vbclq": VBCLQ, "lsbo": LSBO, "compf": COMPF}
# CUTMARG は入れない (親の決定、2026-12-03: P の下見で =1・=t とも既定より遅い。deep_chromatic_20261203 8 節)
# combo7 (GU3W、hybrid_20261202 39 節: 10 問で 1T 8 勝 3 敗・4T 4 勝 2 敗)。HJZ2 の 1a607e6e13 (未引きの腕を乱数で選ぶ) 以降の版で回す
# LCGPASS=1 (HNG2、treeconf_20261203 5 節、fuzz は hyb + LCGPASS の 1T・4T で誤答 0) も combo7 に入れる (親の決定)。Gm3w の HYBRID h は入れない
COMBO7 = {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "su", "ENOMOTO_MIP_LCGPASS": "1"}
ONLY = {"tree0": "t1", "scap": "t1", "waitprune": "t4"}
ALL = {}
for _e in CANDS.values():
    for _k, _v in _e.items():
        assert ALL.get(_k, _v) == _v, f"{_k} の値が食い違う"
        ALL[_k] = _v
CANDS["all"] = ALL
# all の腕は combo7 なし (all) と combo7 あり (allc7) を並べる (親の決定)。combo7 は単独の腕も置く
CANDS["combo7"] = COMBO7
# combo7hw: combo7 の HYBRID に h (根のヒューリスティクスの合間の呼び口) と w (腕の 1 回を当たりの率の比で伸ばす) を足す (Gm3w、lcg_20261202 21〜23 節、親の決定。d は入れない)
COMBO7HW = dict(COMBO7, ENOMOTO_MIP_HYBRID=COMBO7["ENOMOTO_MIP_HYBRID"] + "hw")
CANDS["combo7hw"] = COMBO7HW
ALLC7 = dict(ALL)
for _k, _v in COMBO7.items():
    assert ALLC7.get(_k, _v) == _v, f"{_k} の値が食い違う"
    ALLC7[_k] = _v
CANDS["allc7"] = ALLC7
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    for name, env in CANDS.items():
        if ONLY.get(name, th) == th:
            CFGS[f"{name}_{th}"] = dict(env)
PLAN = list(CFGS)
