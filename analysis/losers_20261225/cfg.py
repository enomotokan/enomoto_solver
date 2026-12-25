"""losers (HEAD5 12-25 14:56): sidebyside で HiGHS に負けた 28 問を、今日の既定化・直しが入った先端で当方だけ測り直す。
BUILD: def を回すコミット (始める時の先端 57caf001f1 に固定。run.py が確かめる)。作業木 /home/user/es_tip (cargo build --release の .so を python/ に置いたもの)。
PREV: 並べ比べの版 a705edf3b9 (作業木 /home/user/es_sbs)。同じ台での版どうしの比のため、HiGHS に負けていたスレッド数の側だけ回す。
HiGHS の値は sidebyside の結果をそのまま使う (ここでは回さない)。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。"""
BUILD = "57caf001f1fec9192cc8ab4b77d99a21981ab914"  # 2026-12-25 15:00 UTC ごろの先端
PREV_BUILD = "a705edf3b944c59bbdbe1f1f83879a61677c14b6"  # sidebyside の版
PREV_WT = "/home/user/es_sbs"
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = {}
    CFGS[f"prev_{th}"] = {}


def KIND(cfg):
    return cfg.rsplit("_", 1)[0]
