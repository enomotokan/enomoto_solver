"""rel240e の本番 (240 問を今の既定と PyPI 0.2.1 で比べる、利用者の依頼・HEAD5 2026-12-18) の設定。
analysis/rel240e_prep_20261214/cfg.py の写しで、腕を def と v021 だけにした (HiGHS・SCIP・前の版は入れない)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: 今の版の腕 (def) を回すコミット。**回す前にその時の先端に書き換えてコミットする**。run.py が確かめる。
腕の種類 (run.py の KIND):
- def: BUILD の既定 (環境変数なし)。この作業木を build_checked.sh (cargo build --release と pip install -e .) で入れたもの。
- v021: PyPI の enomoto-solver 0.2.1 の既定。別の venv `<repo>/.v021env` (--system-site-packages)、wheel は枝 wheels-v021 のもの
  (PyPI からは取らない)。rel240d と同じ (rel240d の README 2 節の 4)。"""
BUILD = "1f2b738e267f119c52cc230e8ff2ae7abac92b3b"  # 2026-12-18 12:44 UTC の先端。cargo test・check_default 全部一致 (ALLBACK は既定化されず試作のまま)
PREV_BUILD = "PLACEHOLDER"  # 前の版の腕は使わない (run.py の読み込みのために置くだけ)
PREV_WT = "PLACEHOLDER"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"v021_{th}"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
