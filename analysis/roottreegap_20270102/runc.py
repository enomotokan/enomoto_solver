"""C をまとめて回す: python3 runc.py <書き出しの所> [腕 (, でつなぐ)] [秒=200] [節=1000] [種=1] → sciptree.jsonl、hrows.jsonl。4 本並べ。節の数で比べるので、並べた影響は「届いた節の数」だけに出る。済んだものは飛ばす。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from common import *
S = Path(sys.argv[1]); A = (sys.argv[2] if len(sys.argv) > 2 else "base,fsb,cut,bfs,prop,scut,hrow").split(","); TL, NL, seed = (sys.argv[3:6] + ["200", "1000", "1"][len(sys.argv[3:6]):]); E = os.environ | {"OPENBLAS_NUM_THREADS": "1", "RTG_PB": "1"}; O = D / "sciptree.jsonl"
done = {(r["problem"], r["arm"], r["seed"]) for r in map(json.loads, open(O))} if O.exists() else set()
def run(c, tl):
    try: return subprocess.run([sys.executable] + c, env=E, capture_output=True, text=True, timeout=tl, cwd=D).stdout.strip()[-400:] or "出力なし"
    except subprocess.TimeoutExpired: return "時間切れで止めた"
def hr(p):
    if (S / f"{p}_t0_info.json").exists() and not (S / f"{p}_t0_hrow.mps").exists(): o = run(["hrows.py", str(S / f"{p}_t0"), "120"], 300); open(D / "hrows.jsonl", "a").write(o + "\n"); print(o, flush=True)
def one(q):
    a, p = q
    if (p, a, int(seed)) in done or not (S / f"{p}_t0_info.json").exists(): return
    o = run(["sciptree.py", p, str(S / f"{p}_t0"), a, str(O), NL, TL, seed], float(TL) * 2 + 60); print(o if p in o else (p, a, o), flush=True)
P = os.environ["RTG_P"].split(",") if "RTG_P" in os.environ else C + ["supportcase42"]
with ThreadPoolExecutor(4) as ex: list(ex.map(hr, P)); list(ex.map(one, [(a, p) for a in A for p in P]))
