"""CONFORDER の数え (根だけ): python3 root.py python の置き場 出力.jsonl 並列 秒の上限 形(o,a,b) 並び(x1,q1) 問題... (@p58 @bench)
木の入口 (根の発見法の後) で止める。形 o を先に回し、外側もサブ MIP も丸めの矛盾が 1 回もない問題は a を省く (重みが 0 のままで o と同じ)。続きから回る。1T・種 1。
秒は並列で回すので目安。解の出どころ・秒・値はログの new incumbent の行から取る"""
import json, os, re, subprocess, sys, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb
py, out, par, lim = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
sets = json.load(open(R / "analysis/pairrow_20261225/sets.json")); C = R / ".miplib_cache"
P = list(dict.fromkeys(q for a in sys.argv[7:] for q in (sets[a[1:]] if a[0] == "@" else [a])))
done = {(d["p"], d["v"], d["arm"]): d for d in map(json.loads, open(out))} if out.exists() else {}
def mps(p, v):
    f = Path(rb.fetch(p, C))
    if v == "x1": return f
    g = C / f"{p}__{v}.mps"
    if not g.exists():
        t = g.with_suffix(".tmp"); subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(f), str(t), v[1:]], check=True, capture_output=True); t.rename(g)
    return g
def run(p, v, arm):
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=py, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_CONFORDER="stop")
    if arm != "o": env["ENOMOTO_MIP_CONFORDER"] = arm
    t = time.time()
    try:
        q = subprocess.run([sys.executable, str(R / "analysis/viagg_20261226/solve1.py"), str(mps(p, v)), str(lim), "1"], env=env, cwd=R, capture_output=True, text=True, errors="replace", timeout=lim * 2 + 200)
        log, rc = q.stdout + q.stderr, q.returncode
    except subprocess.TimeoutExpired as e:
        log, rc = (e.stdout or b"").decode(errors="replace") + (e.stderr or b"").decode(errors="replace"), "timeout"
    pr = {}
    for k, w, how, fx, n, nc, fo in re.findall(r"^CONFORD (\w+) (\w+) how (\d) fixed (\S+) of (\d+) conflicts (\d+) found (\w+)", log, re.M):
        e = pr.setdefault(k + "_" + w, dict(n=0, conf=0, cap=0, full=0, found=0, fix=[], nc=0))
        e["n"] += 1; e[("full", "conf", "cap")[int(how)]] += 1; e["found"] += fo == "true"; e["nc"] += int(nc)
        if how == "1": e["fix"].append(float(fx))
    wt = Counter(); 
    for w, k, n, ch in re.findall(r"^CONFORDW (\w+) weighted (\d+) of (\d+) changed (\w+)", log, re.M): wt[w + ("_w" if int(k) else "_0") + ("_ch" if ch == "true" else "")] += 1
    inc = [[float(z), float(s), h] for z, s, h in re.findall(r"^MIP: new incumbent (\S+) at node \d+ \((\S+)s\) \[(.*?)\]", log, re.M)]
    e = re.findall(r"^CONFORDEND inc (\S+) bound (\S+) ticks (\S+) secs (\S+) restarts (\d+)", log, re.M); r = re.findall(r"^RESULT (.*)$", log, re.M)
    d = dict(p=p, v=v, arm=arm, rc=rc, end=e[0] if e else None, res=json.loads(r[-1]) if r else None, pr=pr, wt=wt, first=inc[0] if inc else None, last=inc[-1] if inc else None, ninc=len(inc), wall=round(time.time() - t, 1))
    if not e and not r: d["tail"] = log[-300:]
    with open(out, "a") as f: f.write(json.dumps(d, ensure_ascii=False) + "\n")
    return d
def one(j):
    p, v = j
    try:
        o = done.get((p, v, "o")) or run(p, v, "o")
        for a in sys.argv[5].split(","):
            if a == "o" or (p, v, a) in done: continue
            if a == "a" and not any(e["nc"] for e in o["pr"].values()): continue
            if not o["pr"]: continue  # 丸めを 1 回も回さない
            run(p, v, a)
    except Exception as e: print(p, v, repr(e)[:300], flush=True)
J = [(p, v) for v in sys.argv[6].split(",") for p in P]
with ThreadPoolExecutor(par) as ex: list(ex.map(one, J))
