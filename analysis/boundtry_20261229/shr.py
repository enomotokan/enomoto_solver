"""8 節の数え: BT_PKG=... [BT_SEED=1] python3 shr.py 出力.jsonl 並べる数 問題|組... (組は sets.json か p58)。1 問 1 行、あるものは飛ばす"""
import json, sys
argv = sys.argv[1:]; sys.argv = ["exh.py", argv[0]]
import importlib; X = importlib.import_module("exh"); T = X.T; import os, re, time, subprocess, hashlib, concurrent.futures as cf
OUT = T.D / argv[0]; LOG = T.D / "log" / OUT.stem; TL = 300.0; T0 = time.time()
def run(n, tag, tl, env):
    p = subprocess.run([sys.executable, str(T.D / "worker.py"), str(T.WT / ".miplib_cache" / f"{n}.mps"), repr(tl), "-", "-"], cwd="/", env=T.BASE | env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", timeout=tl * 3 + 1200)
    k = [s[:300] for s in p.stderr.splitlines() if X.KEEP.match(s) or "ROOTLCG" in s or "panicked" in s]; f = LOG / n / f"{tag}.txt"; f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("\n".join(k[:80] + ["..."] + k[-80:] if len(k) > 160 else k) + "\n" + p.stdout + f"rc {p.returncode}\n")
    try: r = json.loads(p.stdout.splitlines()[-1])
    except Exception: r = dict(status=f"crash rc {p.returncode}", bound=None, objective=None, time=0.0)
    m = re.search(r"FORMSTAGE L: root loop end lb (\S+) incumbent (.*) secs ([\d.]+)", p.stderr); q = re.search(r"lcg closed (\w+) incumbent (.*) conflicts (\d+) lcg secs ([\d.]+) free columns (\d+) -> (\d+)", p.stderr)
    r["R"] = [tuple(map(int, x)) for x in re.findall(r"FORMSTAGE R: root cuts end after presolve (\d+): free columns (\d+), first (\d+)", p.stderr)]
    if m and q: r["L"] = dict(lb=float(m[1]), inc0=m[2], t=float(m[3]), closed=q[1] == "true", inc1=q[2], conf=int(q[3]), lcg=float(q[4]), free0=int(q[5]), free1=int(q[6]))
    return r
def job(n):
    if T.stop.is_set() or time.time() - T0 > 60 * float(os.environ.get('SHR_MIN', '95')): return   # 裏の上限 2 時間の前に、新しい問題を始めるのをやめる
    t0 = time.time(); r = dict(problem=n, opt=T.opt(n), seed=T.BASE["ENOMOTO_T_MIP_SEED"]); E = dict(ENOMOTO_MIP_FORMSTAGE="xRL")
    try:
        a = run(n, "r", TL, E); l = a.get("L")
        if l and not l["closed"] and l["lcg"] < 0.95 * l["t"]: a = run(n, "r2", 2 * l["t"] + 10, E); l = a.get("L")
        r["r"] = a; r["hit"] = l is not None
        if l:
            r["d"] = run(n, "d", l["t"] + l["lcg"], {}); o, z = r["opt"], a["objective"]
            r["d_full"] = run(n, "d_full", TL, {}) if n not in PIL else None
            if l["closed"] and o is not None and (z is None or abs(z - o) > 1.01e-4 * max(1, abs(o))): r["WRONG"] = [z, o]; T.stop.set()
    except Exception as e: r["end"] = f"台本の誤り {type(e).__name__} {str(e)[:200]}"
    r["wall"] = round(time.time() - t0, 1)
    with T.lock: open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M"), n, r.get("r", {}).get("status"), r.get("r", {}).get("time"), r.get("r", {}).get("R"), r.get("r", {}).get("L"), "| 既定", {k: r["d"][k] for k in ("status", "objective", "bound", "time")} if "d" in r else None, r.get("end", ""), "**誤り**" if "WRONG" in r else "", flush=True)
if __name__ == "__main__":
    S = json.loads((T.D / "sets.json").read_text()); PIL = set(); done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    M = T.WT / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat boundtry shr\n"); so = next((T.PKG / "enomoto_solver").glob("_core*.so")).read_bytes(); assert b"FORMSTAGE R: root cuts end" in so, "R の入った版でない"; print("版", hashlib.sha256(so).hexdigest()[:16], flush=True)
    try:
        with cf.ThreadPoolExecutor(int(argv[1])) as ex: list(ex.map(job, [n for a in argv[2:] for n in S.get(a, [a]) if n not in done]))
    finally: M.unlink(missing_ok=True)
    print("**誤りで止めた**" if T.stop.is_set() else "済み")
