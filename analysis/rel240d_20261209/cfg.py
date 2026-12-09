"""rel240d (統合の一区切りで回す 240 問の比べ直し、HEAD5 の依頼 2026-12-09) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: 全分担をこのコミットの src・python・Cargo.*・pyproject.toml で回す (run.py が確かめる)。**回す前に、その時の先端に書き換えてコミットする** (README 2 節)。
腕の種類 (run.py の KIND):
- def: BUILD の既定 (環境変数なし)。
- nolcg: BUILD の既定から LCG 関係の印を全部切った形 (アブレーション。印の一覧は NOLCG と README 1 節)。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない。rel240c と同じ)。
- highs: HiGHS 1.15.1 (highspy)。run_miplib_benchmark.py --worker-highs (threads、mip_rel_gap = 0、parallel は既定の choose)。vshighs_20261117 と同じ。
- scip: SCIP 10.0.2 (pyscipopt 6.3.0)。--worker-scip (逐次、limits/gap = 0、randomization/randomseedshift = 種)。vsscip_20261117 と同じ。1T だけ。"""
BUILD = "PLACEHOLDER"
# LCG 関係の印を全部切る (README 1 節の表。既定で入っているものだけを切る)
NOLCG = {}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"nolcg_{th}"] = dict(NOLCG)
    CFGS[f"v021_{th}"] = {}
    CFGS[f"highs_{th}"] = {}
CFGS["scip_t1"] = {}
def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
