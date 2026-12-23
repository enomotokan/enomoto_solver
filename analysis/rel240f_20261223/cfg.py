"""rel240f の設定 (240 問を今日 (2026-12-23) の既定がそろった先端の既定 1 腕だけで回す、HEAD5 の依頼。前の rel240 の結果と並べて今の既定の位置を見る)。
analysis/rel240e_20261218/cfg.py の写しで、腕を def だけにした。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: def を回すコミット。**回す前にその時の先端に書き換えてコミットする**。run.py が確かめる。
- def: BUILD の既定 (環境変数なし)。この作業木を build_checked.sh (cargo build --release と pip install -e .) で入れたもの。"""
BUILD = "PLACEHOLDER"  # GZRx の RHDIVE rhd0 の既定化の後の先端に決める
PREV_BUILD = "PLACEHOLDER"  # 前の版の腕は使わない (run.py の読み込みのために置くだけ)
PREV_WT = "PLACEHOLDER"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
