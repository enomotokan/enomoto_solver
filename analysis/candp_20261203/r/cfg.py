"""candp の取り直し (r) の設定: rtc・hyb・all を直しの入った版で測り直す (def も同じ版で)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
直し: HJZ2 の NODEROLE `r` の根の潜りの時間の上限 (bbdfa7dae3)、GU3W の HYBRID の時間の越え (6fdee7b2d の手前) と役の 1 回を自然な単位にする
文字 `u` (81b872578、試作の文字なので hyb・all の HYBRID に `u` を足して elrapgtu にする。GU3W の指定)。
all は ../cfg.py の all と同じで、HYBRID だけ elrapgtu。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import importlib.util
_s = importlib.util.spec_from_file_location("cfg1", Path(__file__).resolve().parents[1] / "cfg.py")
_c = importlib.util.module_from_spec(_s); _s.loader.exec_module(_c)
BUILD = "e1dfe21b8d71b4136330af820521c71b20ca22a5"
RTC = {"ENOMOTO_MIP_NODEROLE": "rtc"}
HYB = {"ENOMOTO_MIP_HYBRID": "elrapgtu", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "s"}
ALL = dict(_c.CANDS["all"], ENOMOTO_MIP_HYBRID="elrapgtu")
CANDS = {"rtc": RTC, "hyb": HYB, "all": ALL}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    for name, env in CANDS.items():
        CFGS[f"{name}_{th}"] = dict(env)
PLAN = list(CFGS)
