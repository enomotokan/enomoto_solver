"""rel240b (段階 2) の設定。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: 全分担をこのコミットの src・python・Cargo.*・pyproject.toml で回す (run.py が確かめる)。HEAD5 の指定 (2026-12-03)。
既定に入った 4 件 (WPROD 0897e124d、pre = PREMARG+FACEEFF 75b8a8092、rcmix = ROOTCAP_SMOOTH+MIXSLICE ea2459437、
cand4 = DEPDROP=s・ROWDOM・GFRST・VB_RELAX 53ebf0671) と、OBJPROBE p の学習の直し (6c2b1c473) を含む。
- v021: PyPI の enomoto-solver 0.2.1 の既定 (別の venv `<repo>/.v021env`、wheel は枝 wheels-v021 のもの。PyPI からは入れない)。
- def: BUILD の既定 (new_def)。
- sms: def + ENOMOTO_MIP_SMS=p (Fd1i、analysis/deep_murg_20261203)。SMS=p が働く問題 (scan_sms.jsonl) だけ測る。"""
BUILD = "d19f4afa3ad341a4522da64a1d80d1b888713625"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"v021_{th}"] = {}
    CFGS[f"def_{th}"] = {}
    CFGS[f"sms_{th}"] = {"ENOMOTO_MIP_SMS": "p"}
