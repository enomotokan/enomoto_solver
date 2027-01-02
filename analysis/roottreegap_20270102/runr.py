"""B の続き: python3 runr.py <書き出しの所> → rootforce.jsonl に nosb・nosb+sep:gomorymi、rootprop.jsonl に自前の試し固定 (sciptree の prop、節 1、根 80 秒まで)。none・fix の腕は SCIP の根の強分枝を含み、fix の腕の probing・obbt は動いていなかったため。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
import time
while os.path.exists("/tmp/claude-0/s/447483074584/scratchpad/hold"): time.sleep(2) # push の切れ目
S = Path(sys.argv[1]); P = B + ["neos-3024952-loue", "neos-5195221-niemur", "leo1", "uct-subprob", "lotsize"]; E = os.environ | {"OPENBLAS_NUM_THREADS": "1", "RTG_PB": "20"}
DONE = {(r["arm"], r["problem"]) for r in map(json.loads, open(D / "rootforce.jsonl"))} | ({("prop", r["problem"]) for r in map(json.loads, open(D / "rootprop.jsonl"))} if (D / "rootprop.jsonl").exists() else set())
def hr(p):
    if not (S / f"{p}_t0_hrow.mps").exists():
        try: o = subprocess.run([sys.executable, "hrows.py", str(S / f"{p}_t0"), "150"], env=E, capture_output=True, text=True, timeout=400, cwd=D).stdout.strip()[-400:]; open(D / "hrows.jsonl", "a").write(o + "\n"); print(o, flush=True)
        except subprocess.TimeoutExpired: print(p, "hrows 時間切れ", flush=True)
def one(q):
    a, p = q; pre = str(S / f"{p}_t0"); c = ["sciptree.py", p, pre, "prop", str(D / "rootprop.jsonl"), "1", "140"] if a == "prop" else ["rootforce.py", p, pre, a, str(D / "rootforce.jsonl"), "90"]
    try: print(subprocess.run([sys.executable] + c, env=E, capture_output=True, text=True, timeout=400, cwd=D).stdout.strip()[-200:] or (p, a, "出力なし"), flush=True)
    except subprocess.TimeoutExpired: print(p, a, "時間切れで止めた", flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(hr, P)); list(ex.map(one, [(a, p) for a in ("nosb", "nosb+sep:gomorymi", "prop") for p in P if (a, p) not in DONE]))
