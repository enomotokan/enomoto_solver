"""G1 のまとめの前後 (2 つのビルド) の比べ。python3 g1_ab.py path 元の作業木 出力.jsonl で P58 + 12 問の道筋 (def のノード上限は g1_p58.jsonl と同じ)、
python3 g1_ab.py ir 元の作業木 出力.jsonl で 12 問の命令数 (ノード上限はふるいと同じ)。4 本並列、続きから回る。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import g1_arms as ga
D = Path(__file__).resolve().parent; W = D.parents[2]; MODE, BASE, OUT = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
SO = D.parent / "logs" / "slowclk.so"; SO.parent.mkdir(exist_ok=True)
if MODE == "ir": subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(SO), str(D / "slowclk.c")], check=True)
nl = {p: ga.NL.get(p) for p in ga.P}
if MODE == "ir": nl.update({"neos-860300": 30, "ran14x18-disj-8": 130, "roll3000": 130, "neos-1456979": 30})  # ふるいと同じ短い上限
if MODE == "path": nl = {**nl, **{r["p"]: r["nl"] for r in map(json.loads, open(D / "g1_p58.jsonl")) if r["a"] == "def"}}
R = {(r["p"], r["a"]): r for r in map(json.loads, open(OUT))} if OUT.exists() else {}; lock = threading.Lock()
def go(j):
    p, a = j
    if j in R: return
    w = BASE if a == "base" else W
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=str(w / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DYNCOUNT="lp", **({"ENOMOTO_MIP_NODE_LIMIT": str(nl[p])} if nl[p] else {}))
    c = [sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(W / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "1"]
    if MODE == "ir": e.update(LD_PRELOAD=str(SO), SLOWCLK="60"); c = ["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null"] + c
    q = subprocess.run(c, env=e, capture_output=True, text=True, cwd="/")
    if q.returncode < 0: return
    o = next((json.loads(l) for l in reversed(q.stdout.strip().splitlines()) if l.startswith("{")), {}); d = next((json.loads(l[9:]) for l in q.stderr.splitlines() if l.startswith("DYNCOUNT {")), {}); m = re.search(r"I\s+refs:\s+([\d,]+)", q.stderr)
    r = R[j] = {"p": p, "a": a, "nl": nl[p], "status": o.get("status"), "key": [o.get("nodes"), d.get("lp_iters"), o.get("objective"), o.get("bound")], "t": o.get("time"), "ir": int(m[1].replace(",", "")) if m else None}
    with lock:
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, a, r["status"], r["key"], r["ir"], flush=True)
with ThreadPoolExecutor(4) as x: list(x.map(go, [(p, a) for p in nl for a in ("base", "new")]))
P = [p for p in nl if (p, "base") in R and (p, "new") in R]
bad = [p for p in P if R[p, "base"]["key"] != R[p, "new"]["key"] or R[p, "new"]["key"][0] is None]
print("まとめ", MODE, "比べた", len(P), "時間切れ", sum(R[p, a]["status"] == "time_limit" for p in P for a in ("base", "new")), "道筋が違う", len(bad), *bad)
if MODE == "ir":
    import math; v = {p: 100 * math.log(R[p, "new"]["ir"] / R[p, "base"]["ir"]) for p in P}
    print("命令数 %", *[f"{p} {x:+.3f}" for p, x in v.items()], "| 平均 %+.3f" % (sum(v.values()) / len(v)))
