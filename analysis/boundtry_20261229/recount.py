"""LCG が 0 回だった 7 問の U の手順を、直した既定 (LCGBANK_Q0=1) を相手に数え直す (直列・種 2): python3 recount.py
手順の側 (a)(b) は変わらない: 形 1 は木の中だけで働き、(a) は根のカットの終わりで止め、試しは LCGBANK=0 (try.py の LCGOFF)。(c) と既定 300 秒だけを測り直す"""
import json, os
from pathlib import Path
import sys; sys.argv = ["try.py", "recount.jsonl"]; os.environ["BT_SEED"] = "2"
import importlib; T = importlib.import_module("try"); D = T.D
P = "neos-4532248-waihi neos-5107597-kakapo glass4 neos-4338804-snowy supportcase42 map16715-04 rd-rplusc-21".split()
R = {r["problem"]: r for f in ("serial_s2.jsonl", "ser.jsonl") for r in map(json.loads, open(D / f)) if r["arm"] == "row"}
M = T.WT / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat recount\n")
try:
    with open(D / "recount.jsonl", "a") as F:
        for n in P:
            r = R[n]; sg = -1 if T.objrow(T.WT / ".miplib_cache" / f"{n}.mps")[2] else 1; q = dict(problem=n, seed=2, L=r["L"], B=r["B"], T=r["T"], opt=r["opt"], c_off=r["c"], c300_off=r["c300"])
            for k, t in (("c", r["T"]), ("c300", 300.0)):
                x, _ = T.solve(n, D / "log/recount" / n / f"{k}.txt", t, dict(ENOMOTO_MIP_LCGBANK_Q0="1")); q[k] = None if x["bound"] is None else sg * x["bound"]; q[k + "_status"] = x["status"]; q[k + "_time"] = x["time"]; q[k + "_obj"] = x["objective"]
            q["win"] = q["B"] - q["c"] > max(1e-4 * max(abs(q["B"]), abs(q["c"])), 1e-6); q["close"] = (q["B"] - q["c"]) / (q["opt"] - q["c"]) if q["opt"] > q["c"] else None
            F.write(json.dumps(q) + "\n"); F.flush(); print(q, flush=True)
finally: M.unlink(missing_ok=True)
