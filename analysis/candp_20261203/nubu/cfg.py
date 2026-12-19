"""neos-3083819-nubu の誤答 (hyb_t1 種 3、既定の OBJPROBE p の学習の誤り) の直し (Gm3w、6c2b1c473) の確かめ:
直しの入った版で、candp の 12 設定 (../cfg.py) と取り直しの hyb・all (HYBRID=elrapgtu、../r/cfg.py) を、種 1〜3 × {1T, 4T}、60 秒で回す。"""
import importlib.util
from pathlib import Path
def _load(p):
    s = importlib.util.spec_from_file_location(p.stem + str(abs(hash(p))), p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
_d = Path(__file__).resolve().parents[1]
_a = _load(_d / "cfg.py"); _r = _load(_d / "r" / "cfg.py")
BUILD = "b615fec162cd4b96015b73d32101aece7445a506"
CFGS = dict(_a.CFGS)
for th in ("t1", "t4"):
    CFGS[f"hybu_{th}"] = dict(_r.CFGS[f"hyb_{th}"])
    CFGS[f"allu_{th}"] = dict(_r.CFGS[f"all_{th}"])
SHARDS = {"shards": [[["neos-3083819-nubu", c, s, 60] for s in (1, 2, 3) for c in CFGS]]}
