"""sidebyside の設定 (当方の先端と HiGHS 1.16.1 を同じ台で 1 問ずつ並べて測る、HEAD5 12-24 の依頼)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: def を回すコミット (始める時の先端に固定。run.py が確かめる)。
- def: BUILD の既定 (環境変数なし)。BUILD の作業木を build_checked.sh (cargo build --release と pip install -e .) で入れたもの。
- highs: HiGHS 1.16.1 (highspy)。run_miplib_benchmark.py --worker-highs (threads 1 / 4、mip_rel_gap = 0、parallel は既定の choose)。rel240d と同じ。"""
BUILD = "a705edf3b944c59bbdbe1f1f83879a61677c14b6"  # 2026-12-24 05:10 UTC ごろの先端 (始める時の先端に固定)
PREV_BUILD = "PLACEHOLDER"  # 前の版の腕は使わない (run.py の読み込みのために置くだけ)
PREV_WT = "PLACEHOLDER"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"highs_{th}"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
