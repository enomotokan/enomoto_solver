"""memguard (analysis/hang_20261129 の 8 節) の P の比べの設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド (run.py の TH)。
形は analysis/nodewarm_20261129/cfg.py と同じ (summ.py・plan.py・run.py はその写し)。
- def: 既定 (MEMGUARD・TAB_MEMCAP・DL_SLOW のどれも入った、d3fd6fbe69 以降)。
- old: 3 つとも切った前の形 (`ENOMOTO_MIP_MEMGUARD=0` + `ENOMOTO_T_MIP_TAB_MEMCAP=0` + `ENOMOTO_MIP_DL_SLOW=0`)。summ.py は BASE (old) を基準に、
  def を比べる (比 = def / old = 直しを入れた形 / 前の形)。
- P (plan.py → shards_P.json): MIPLIB の 58 問 × 種 1〜3 × {old_t1, def_t1, old_t4, def_t4}、60 秒。"""
OLD = {"ENOMOTO_MIP_MEMGUARD": "0", "ENOMOTO_T_MIP_TAB_MEMCAP": "0", "ENOMOTO_MIP_DL_SLOW": "0"}
CFGS = {"old_t1": dict(OLD), "old_t4": dict(OLD), "def_t1": {}, "def_t4": {}}
BASE = "old"
P1 = {1: ("def", {}, True, True, "memguard_20261130")}
PLAN = ["old_t1", "def_t1", "old_t4", "def_t4"]
