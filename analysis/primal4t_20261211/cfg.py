"""primal4t の設定 (HEAD5 の依頼、2026-12-10)。4 スレッドだけ。
BUILD: 全分担をこのコミットの src・python・Cargo.*・pyproject.toml で回す (run.py が確かめる)。FcsJ の根の一括の既定化
(PRELCG・ROOTLCG・RR2・ROOTLPP=twx) はこの時点で push されていない (どれも env_str の既定オフ) ので、取り込んだ先端で始めた (README 1 節)。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない)。
- def: BUILD の既定。"""
BUILD = "7e562b37e11ffc40a861ad4e3fa7dba843d7e07e"
CFGS = {"v021_t4": {}, "def_t4": {}}
