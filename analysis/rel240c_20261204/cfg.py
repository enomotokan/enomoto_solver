"""rel240c の設定 (HEAD5 の依頼、2026-12-04)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: 全分担をこのコミットの src・python・Cargo.*・pyproject.toml で回す (run.py が確かめる)。LCGBANK=pi・LSBOOST=od の既定化と
FEAS_EARLY_SPLIT を既定から外す直しの 3 つが入った先端 (README 1 節)。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない)。
- def: BUILD の既定。"""
BUILD = "3ebfad861ca6716428478ef79e5e62e1d05fe953"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"v021_{th}"] = {}
    CFGS[f"def_{th}"] = {}
