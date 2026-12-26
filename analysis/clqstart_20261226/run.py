"""clqstart (HEAD5 12-26 06:07): クリークの分離の始点 500 個の上限をなくし LP の手間で止める試作 ENOMOTO_MIP_CLQSTART (=1) と既定 (=0)。1T・直列。
python3 run.py solve 種,種 [問題 ...] : 300 秒の解く比べ (res.jsonl、既定の問題は P58、腕の順は番号と種の偶奇で入れ替える)。
python3 run.py screen : P58 を種 1・=1 だけで解き、始点 500 個を越えた回数を見る (res.jsonl に残るので solve で使い回す)。
python3 run.py root 問題 [TL] : 根のカットのループの終わりまで (CUTSTOP_LOG の最初の行で止める)。ラウンドの下界を root.jsonl に。続きから回る。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
P58 = json.load(open(W / "analysis/lcggain_20261208/p58.json"))
SRC = subprocess.run(["git", "-C", str(W), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
M = W / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat clqstart\n"); atexit.register(lambda: M.unlink(missing_ok=True))
def cmd(p, s, v, tl):
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_CUTSTOP_LOG": "1", "ENOMOTO_MIP_CLQSTART": v}
    return [sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", str(tl), "--threads", "1"], e
def solve(p, s, v):
    OUT = D / "res.jsonl"
    if OUT.exists() and any((r["p"], r["s"], r["v"]) == (p, s, v) for r in map(json.loads, open(OUT))): return
    c, e = cmd(p, s, v, 300)
    try: q = subprocess.run(c, env=e, capture_output=True, text=True, errors="replace", timeout=700); o, t = q.stdout.strip().splitlines(), q.stderr
    except subprocess.TimeoutExpired: o, t = [], ""
    x = json.loads(o[-1]) if o and o[-1].startswith("{") else {"status": "crash"}
    k = [(int(a), int(b), int(n)) for a, b, n in re.findall(r"CLQSTART: (\d+) cuts \(limit (\d+)\) from (\d+) starts", t)]
    r = {"p": p, "s": s, "v": v, "src": SRC, "at": time.strftime("%m-%d %H:%M"), "calls": len(k), "over500": sum(n > 500 for *_, n in k), "maxstart": max((n for *_, n in k), default=0), "stopped": t.count("(stopped by work)"), "result": x}
    open(OUT, "a").write(json.dumps(r) + "\n"); print(p, s, v, x["status"], x.get("time"), x.get("nodes"), x.get("objective"), x.get("bound"), r["over500"], r["stopped"], flush=True)
m = sys.argv[1]
if m == "screen":
    for p in P58: solve(p, 1, "1")
elif m == "solve":
    for s in map(int, sys.argv[2].split(",")):
        for i, p in enumerate(sys.argv[3:] or P58):
            for v in ("01" if (i + s) % 2 else "10"): solve(p, s, v)
else:
    p, tl = sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3600; OUT = D / "root.jsonl"
    for v in "10":
        if OUT.exists() and any((r["p"], r["v"]) == (p, v) for r in map(json.loads, open(OUT))): continue
        c, e = cmd(p, 1, v, tl); t0 = time.time(); L = []; end = None
        q = subprocess.Popen(c, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        for l in q.stdout:
            if re.search(r"root LP |cut round|CLQSTART|CUTSTOP|cut loop|Root cuts|^\{", l): L.append([round(time.time() - t0, 1), l.strip()[:400]])
            if "CUTSTOP" in l and "round" in l: end = l.strip(); break
        q.kill(); q.wait()
        open(OUT, "a").write(json.dumps({"p": p, "v": v, "src": SRC, "wall": round(time.time() - t0, 1), "end": end, "log": L}) + "\n"); print(p, v, round(time.time() - t0, 1), end, flush=True)
print("全部終わり")
