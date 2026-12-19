"""rel240d (統合の一区切りで回す 240 問の比べ直し、HEAD5 の依頼 2026-12-09) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: 全分担をこのコミットの src・python・Cargo.*・pyproject.toml で回す (run.py が確かめる)。**回す前に、その時の先端に書き換えてコミットする** (README 2 節)。
腕の種類 (run.py の KIND):
- def: BUILD の既定 (環境変数なし)。
- nolcg: BUILD の既定から LCG 関係の印を全部切った形 (アブレーション。印の一覧は NOLCG と README 1 節)。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない。rel240c と同じ)。
- highs: HiGHS 1.16.1 (highspy)。run_miplib_benchmark.py --worker-highs (threads、mip_rel_gap = 0、parallel は既定の choose)。worker は vshighs_20261117 と同じ。
  1.16 では choose で 4T の木が複数スレッドになる (README 1.2 節)。
- scip: SCIP 10.0.2 (pyscipopt 6.3.0)。--worker-scip (逐次、limits/gap = 0、randomization/randomseedshift = 種)。vsscip_20261117 と同じ。1T だけ。"""
BUILD = "b50c32e2b2d1f9d51cad8e2a53ad3f48b50576be"  # 2026-12-11 07:57 UTC の先端 (J2UA)。cargo test 514 通過、check_default 全部一致
# LCG 関係の印を全部切る (README 1.1 節)。既定で動く LCG の入口は LCGTHREAD (2 スレッド以上の専用スレッド) と LCGBANK (1 スレッドの取り分、
# 専用スレッドが立たないときの代わり) の 2 つ。子の印 (LCGBANK_FIX・LCGCONT・LINLEARN) は親を切れば働かないが、念のため明示して切る。
# LCGTBL は木の印付きの伝播でも読まれるので切らない。既定で切の印は run.py が ENOMOTO_ の環境変数を全部外してから足すので、置かない
# 2026-12-11 (J2UA): 12-10 に既定に入った根の周りの LCG (PRELCG=APQJUK・ROOTLCG=lo、どれも `=0` で前の形) も切る (README 1.1 節)
NOLCG = {"ENOMOTO_MIP_LCGTHREAD": "0", "ENOMOTO_MIP_LCGBANK": "0", "ENOMOTO_MIP_LCGBANK_FIX": "0", "ENOMOTO_MIP_LCGCONT": "0", "ENOMOTO_MIP_LINLEARN": "0",
         "ENOMOTO_MIP_PRELCG": "0", "ENOMOTO_MIP_ROOTLCG": "0"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"nolcg_{th}"] = dict(NOLCG)
    CFGS[f"v021_{th}"] = {}
    CFGS[f"highs_{th}"] = {}
CFGS["scip_t1"] = {}
def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
