"""6 節 (利用者の案) の数え: python3 exh.py 出力.jsonl 並べる数 問題...  (名前の代わりに sets.json の組も可)
既定の設定に「目的 <= U」を腕 cut (打ち切り値だけ)・row (行も足す) で入れ、(1) 根の終わりまでで残る自由な列 (ログの MIP: SHRINK)、
(2) 半分以下に縮んだ U で最後まで回した結果、(3) 同じ秒の既定、を 1 問 1 行の JSON に足す (あるものは飛ばす)。"""
import json, sys
argv = sys.argv[1:]; sys.argv = ["try.py", argv[0]]
import importlib; T = importlib.import_module("try"); import re, math, time, threading, concurrent.futures as cf, hashlib, subprocess, os
from objrow import objrow
F = T.F; OUT = T.D / argv[0]; LOG = T.D / "log" / OUT.stem; KEEP = re.compile(r"FORMSTAGE|MIP: (SHRINK|root LP |restart|solving the root|the .* closed|new incumbent)|BOUNDTRY")
FILES = {"doon.base": T.WT / ".miplib_cache/doon.base.mps"}; OPT = {"doon.base": 2008.2, "neos-2746589-doon": 2008.2}
def run(n, tag, tl, U=None, cut=None, arm="cut", nodes="-"):
    f = FILES.get(n, T.WT / ".miplib_cache" / f"{n}.mps"); env = {} if cut is None else dict(ENOMOTO_MIP_CUTOFF=repr(cut))
    t = subprocess.run([sys.executable, str(T.D / "worker.py"), str(f), repr(tl), "-" if U is None else repr(U), arm, nodes], cwd="/", env=T.BASE | env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", timeout=tl * 3 + 1200)
    k = [s[:300] for s in t.stderr.splitlines() if KEEP.match(s) or "panicked" in s]; p = LOG / n / f"{tag}.txt"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(k[:80] + ["..."] + k[-80:] if len(k) > 160 else k) + "\n" + t.stdout + f"rc {t.returncode}\n")
    try: r = json.loads(t.stdout.splitlines()[-1])
    except Exception: r = dict(status=f"crash rc {t.returncode}", bound=None, objective=None, time=0.0)
    r["shr"] = [(m[1], int(m[2]), float(m[3]), int(m[4])) for m in re.finditer(r"SHRINK (.*?): restart (\d+), t ([\d.]+)s, .* free columns (\d+) of", t.stderr)]
    return r
def one(n):
    f = FILES.get(n, T.WT / ".miplib_cache" / f"{n}.mps"); sg = -1 if objrow(f)[2] else 1; s = F(T.STEPS.get(n, [0])[0] or 0); o = OPT.get(n) or T.opt(n); TL = float(os.environ.get("EXH_TL", "300"))
    d = run(n, "d", TL); r = dict(problem=n, opt=o, step=float(s), d=d, one=[], two=[])
    if d["status"] in ("optimal", "infeasible"): r["end"] = "既定で解けた"; return r
    g = run(n, "d_root", TL, nodes="1"); L = g["bound"]; Z = g["objective"]; base = next((x[3] for x in g["shr"] if x[0] == "presolve end"), None); r.update(root=g, base=base)
    r["L"] = L = None if L is None else sg * L; r["Z"] = Z = None if Z is None else sg * Z
    if L is None or not base or g["time"] >= TL - 1: r["end"] = "根が終わらない"; return r
    lat = s > 0 and float(s) >= 1e-4 * abs(L); mn = float(s) if lat else max(1e-4 * abs(L), 1e-6); used = 0.0; best = None
    rep = lambda u: (float(math.floor(F(u) / s + F(1, 10**6)) * s) if lat else u)
    # 暫定解があれば U = L + (Z - L) 2^-k (k = 0 は暫定解の 1 刻み下)、なければ下界の最小の幅から倍々で上へ
    us = []; k = 0
    if Z is not None:
        while True:
            u = rep(Z - mn if k == 0 else L + (Z - L) / 2**k); k += 1
            if u < L + (0 if lat else mn) - 1e-9 * abs(L) or (us and u >= us[-1]): break
            us.append(u)
    else: us = [rep(L + mn * 2**i) for i in range(60) if mn * 2**i <= max(abs(L), 1.0)]
    for i, u in enumerate(us):
        if used >= TL: break
        c = u + float(s) / 2 if lat else u; q = {}
        for arm in ("cut", "row"):
            x = run(n, f"1_{i}_{arm}", TL, sg * u, sg * c, arm, "1"); used += x["time"]; q[arm] = x
            fr = [y[3] for y in x["shr"]]; x["left"] = 0 if x["status"] in ("infeasible", "optimal") else min(fr) / base if fr else None
            r["one"].append(dict(U=u, arm=arm, status=x["status"], secs=x["time"], left=x["left"], shr=x["shr"], obj=x["objective"], bound=x["bound"]))
            if x["status"] == "infeasible" and o is not None and (float(u) - sg * o) > 1e-6 * max(1, abs(o)): r["WRONG"] = [u, o]; r["end"] = "誤り"; T.stop.set(); return r
        a = min(("cut", "row"), key=lambda a: (9 if q[a]["left"] is None else q[a]["left"], a)); ok = q[a]["left"] is not None and q[a]["left"] <= 0.5
        if ok and (best is None or Z is None): best = (u, c, a)      # Z があれば上から降りるので最初、なければ下から上がるので最後
        if (Z is not None and ok) or (Z is None and best and not ok): break
    r["used1"] = used
    if best is None: r["end"] = "半分も縮む U がない"; return r
    u, c, a = best; x = run(n, "2", TL, sg * u, sg * c, a); x["U"] = u; x["arm"] = a; r["two"] = x; r["end"] = "済み"
    if x["status"] == "infeasible" and o is not None and u - sg * o > 1e-6 * max(1, abs(o)): r["WRONG"] = [u, o]; T.stop.set()
    r["TT"] = g["time"] + used + x["time"]; r["d2"] = run(n, "3", r["TT"]) if x["status"] in ("infeasible", "optimal") or x["objective"] is not None else None
    return r
def job(n):
    if T.stop.is_set(): return
    t = time.time()
    try: r = one(n)
    except Exception as e: r = dict(problem=n, end=f"台本の誤り {type(e).__name__} {str(e)[:200]}")
    r["wall"] = round(time.time() - t, 1)
    with T.lock: open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); x = r.get("two") or {}; print(time.strftime("%H:%M"), n, r.get("end"), "L", r.get("L"), "Z", r.get("Z"), [(round(y["U"], 4), y["arm"], y["left"] and round(y["left"], 3)) for y in r.get("one", [])], "| 2:", x.get("U"), x.get("arm"), x.get("status"), x.get("objective"), x.get("bound"), x.get("time"), "**誤り**" if "WRONG" in r else "", flush=True)
if __name__ == "__main__":
    S = json.loads((T.D / "sets.json").read_text()); done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    M = T.WT / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat boundtry exh\n"); so = next((T.PKG / "enomoto_solver").glob("_core*.so")).read_bytes(); print("版", hashlib.sha256(so).hexdigest()[:16], flush=True)
    try:
        with cf.ThreadPoolExecutor(int(argv[1])) as ex: list(ex.map(job, [n for a in argv[2:] for n in S.get(a, [a]) if n not in done]))
    finally: M.unlink(missing_ok=True)
    print("**誤りで止めた**" if T.stop.is_set() else "済み")
