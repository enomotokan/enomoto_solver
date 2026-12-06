"""LCGTHREAD の比べの設定 (analysis/lcgthread_20261206)。どれも診断 ENOMOTO_MIP_LCGSHARE_DIAG (取り分の LCG の秒、解き方は変えない) を付ける。
- def: 今の既定 (0 番のスレッドが取り分で LCG を回す)。
- thr: ENOMOTO_MIP_LCGTHREAD=1 (LCG の専用のスレッド 1 本 + 木のスレッド 3 本)。"""
D = {"ENOMOTO_MIP_LCGSHARE_DIAG": "1"}
CFGS = {}
for th in ("t1", "t4"):
    CFGS[f"def_{th}"] = dict(D)
    CFGS[f"thr_{th}"] = dict(D, ENOMOTO_MIP_LCGTHREAD="1")
