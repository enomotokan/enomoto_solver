"""coll2017 の本番 (MIPLIB 2017 collection の benchmark 以外、利用者の依頼・HEAD5 2026-12-19) の設定。analysis/rel240e_20261218/cfg.py の写しで、
腕を def・v021・highs にした (v021 は 2026-12-19 の HEAD5 の追加、利用者の決定)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- def: BUILD の既定 (環境変数なし)。この作業木を build_checked.sh (cargo build --release と pip install -e .) で入れたもの。
- v021: PyPI の enomoto-solver 0.2.1 の既定。別の venv `<repo>/.v021env` (--system-site-packages)、wheel は枝 wheels-v021 のもの
  (PyPI からは取らない。sha256 50372d9388e7f685252dad0057679f9136161410e9c8d7464d4b1f2513751d3f)。rel240e と同じ。
- highs: highspy 1.16.1 で --worker-highs (rel240d の highs 腕と同じ: threads、mip_rel_gap = 0)。run.py が版を確かめる。
BUILD: def を回すコミット (run.py が src・python・Cargo.*・pyproject.toml が BUILD と同じかを確かめる)。"""
BUILD = "1219e19da7fd93421432ca16f8fd078df542379e"  # 2026-12-19 の先端 (binpack の既定化・暫定解の記録の直し 7b48bac50 の後)。check_default 全部一致
PREV_BUILD = "PLACEHOLDER"  # 前の版の腕は使わない (run.py の読み込みのために置くだけ)
PREV_WT = "PLACEHOLDER"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"v021_{th}"] = {}
    CFGS[f"highs_{th}"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
