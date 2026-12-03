"""candp2 (次の既定の候補をまとめて P で測る) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
BUILD: 全分担をこのコミットの src でビルドして回す (run.py が src の差を確かめる)。計測を始める前に、その時の先端に決め直す。
値の出どころ (README の節・確かめた人) は README.md の 1 節の表。
- def: BUILD の既定 (環境変数なし)。時間の越えの直し (DEPEQ・前処理の各段・LCG の伝播の止め) は既定に入っているので def に含まれる。
- 候補 (CANDS) は def に 1 つずつ足した形。all は全部を足した形。
- 片方のスレッドの数でしか道筋が変わらない候補は、そのスレッドの数だけで回す (ONLY)。
  ALNS_TREE0・G5SEQ_SCALE_CAP は 1T だけ (JJTM)、WAITPRUNE は 4T だけ (H7if、1T では何もしない)。
- HYBRID 一式 combo7 (GU3W) は比べの途中。PENDING に置き、決まったら CANDS に移す (VBCLQ=eg も combo7 の結果と合わせて親が決める)。
- CUTMARG は入れない (親の決定、P の下見で =1・=t とも既定より遅い)。"""
BUILD = "PENDING"  # 計測を始める前に先端のコミットを入れる
OBJSTEP = {"ENOMOTO_MIP_OBJSTEP_DEC": "1", "ENOMOTO_MIP_OBJINT": "hfcl"}   # H7if、deep_triptim1_20261203 5・5.4 節 (まとめてよい)
WAITPRUNE = {"ENOMOTO_MIP_WAITPRUNE": "1"}                               # H7if、deep_triptim1_20261203 6 節 (4T だけ)
GAP1UW = {"ENOMOTO_MIP_GAP1": "uw"}                                      # JJTM、deep_chromatic_20261203 5 節 (既定 u に w を足す)
TREE0 = {"ENOMOTO_MIP_ALNS_TREE0": "1"}                                  # JJTM、同 6.2 節 (1T だけ)
SUBFIXS = {"ENOMOTO_MIP_SUBFIX_SAME": "1"}                               # JJTM、同 7 節
SCAP = {"ENOMOTO_MIP_G5SEQ_SCALE_CAP": "1"}                              # JJTM、同 3 節 (1T だけ、係数 C=0.1 は入れない)
RHBSUB = {"ENOMOTO_MIP_RHBUDGET_SUB": "1"}                               # GATE、deep_puriri_20261203 4 節
VBCLQ = {"ENOMOTO_MIP_VBCLQ": "eg"}                                      # GU3W、hybrid_20261202 36 節 (4ad6d3989)
LSBO = {"ENOMOTO_MIP_LSBOOST": "o"}                                      # EwwjY、lsboost_20261202 11 節
CANDS = {"objstep": OBJSTEP, "waitprune": WAITPRUNE, "gap1uw": GAP1UW, "tree0": TREE0, "subfixs": SUBFIXS, "scap": SCAP,
         "rhbsub": RHBSUB, "vbclq": VBCLQ, "lsbo": LSBO}
# CUTMARG は入れない (親の決定、2026-12-03: P の下見で =1・=t とも既定より遅い。deep_chromatic_20261203 8 節)
PENDING = {"combo7": {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "su"},  # GU3W: または n を抜いた elrapgtuf (combo7x)
           }
ONLY = {"tree0": "t1", "scap": "t1", "waitprune": "t4"}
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
        if ONLY.get(name, th) == th:
            CFGS[f"{name}_{th}"] = dict(env)
PLAN = list(CFGS)
