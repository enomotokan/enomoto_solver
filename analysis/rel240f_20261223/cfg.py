"""rel240f の設定 (240 問を今日 (2026-12-23) の既定がそろった先端の既定 1 腕だけで回す、HEAD5 の依頼。前の rel240 の結果と並べて今の既定の位置を見る)。
analysis/rel240e_20261218/cfg.py の写しで、腕を def だけにした。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: def を回すコミット。**回す前にその時の先端に書き換えてコミットする**。run.py が確かめる。
- highs: rel240d と同じ --worker-highs (threads、mip_rel_gap = 0)。shards_highs.json の測り直しだけ。
- def: BUILD の既定 (環境変数なし)。この作業木を build_checked.sh (cargo build --release と pip install -e .) で入れたもの。"""
BUILD = "6e171bfd53bb9e2ed4d9605283ca4ce1d142aa4f"  # 2026-12-23 RHDIVE rhd0 を既定にした先端 (HEAD5 の知らせ)
PREV_BUILD = "PLACEHOLDER"  # 前の版の腕は使わない (run.py の読み込みのために置くだけ)
PREV_WT = "PLACEHOLDER"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    # HiGHS 1.16.1 (highspy)。本番の分担では回さない。shards_highs.json (rel240d の highs 腕との台・日のずれの物差し、20 問) だけで使う
    CFGS[f"highs_{th}"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
