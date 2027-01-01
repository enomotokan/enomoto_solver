"""A の準備: 木に入った直後の問題とカットを書き出して止める。python3 run_dump.py <置き場> [秒=900] [問題 ...]。4 本並べ (1 本 1T)。結果は dump.jsonl。"""
import json, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from common import D, mark, start
from probs import ALL
S = Path(sys.argv[1]).resolve(); S.mkdir(exist_ok=True); TL = float(sys.argv[2]) if len(sys.argv) > 2 else 900.0; P = sys.argv[3:] or ALL; mark("A 書き出し")
def one(p):
    if (S / f"{p}_t0_info.json").exists(): return
    t = time.time(); pr = start(p, {"ENOMOTO_MIP_DIAG_RECUTDUMP": str(S / p), "ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT": "0"}, TL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT); k = threading.Timer(TL + 120, pr.kill); k.start(); w = ""; last = ""
    for l in pr.stdout:
        if l.startswith("{"): last = l.strip()
        if "RECUTDUMP: wrote" in l: w = l.strip()[-260:]; pr.kill(); break
    pr.wait(); k.cancel(); r = dict(problem=p, ok=bool(w), secs=round(time.time() - t, 1), line=w, last=last[:400])
    with open(D / "dump.jsonl", "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r["ok"], r["secs"], r["last"][:150], flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))
