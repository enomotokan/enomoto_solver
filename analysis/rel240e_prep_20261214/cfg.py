"""rel240e (240 問の測り直し) の設定 (analysis/rel240d_20261209/cfg.py の写しに、前の版の腕 `prev` を足した形)。
名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
BUILD: 今の版の腕 (def) を回すコミット。PREV_BUILD・PREV_WT: 前の版の腕 (prev) のコミットと、それをビルドした別の作業木の道。
**回す前に、その時の先端と前の版に書き換えてコミットする** (README 2 節)。run.py が両方の版を確かめる。
腕の種類 (run.py の KIND):
- def: BUILD の既定 (環境変数なし)。この作業木を pip install -e . したもの。
- prev: PREV_BUILD の既定 (環境変数なし)。PREV_WT の python/ を PYTHONPATH の先頭に置いて読ませる (PREV_WT で cargo build --release して、
  target/release/lib_core.so を python/enomoto_solver/_core.cpython-*.so に写しておく。README 2 節)。
- highs: HiGHS 1.16.1 (highspy)。--worker-highs (threads、mip_rel_gap = 0、parallel は既定の choose)。rel240d と同じ。
- scip: SCIP 10.0.2 (pyscipopt 6.3.0)。--worker-scip。1T だけ。rel240d と同じ。"""
BUILD = "PLACEHOLDER"
PREV_BUILD = "PLACEHOLDER"
PREV_WT = "PLACEHOLDER"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"prev_{th}"] = {}
    CFGS[f"highs_{th}"] = {}
CFGS["scip_t1"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
