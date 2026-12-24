"""罰金の列の、費用のいちばん大きい段を下限に固定した問題 (top) と元の問題 (org) を当方で解き比べる: python3 tier.py [分=90] [問題...] → res_tier.jsonl (続きから)
対象: scan.jsonl で、根の LP が下限に置く罰金の列 (連続・一般整数) が 4 本以上ある問題 (1〜3 本は目的を写した列が多いので除く)。
1T・種 1・120 秒。2 腕を同時に回す (同時に 2 本だけ)。問題ファイルの側だけを変え、解き方は変えない。版は es_gapnow。
fixed = 固定した列の数、cost = その費用。top の目的値は元の問題でも同じ値の解になる (上限を下げただけ)。"""
import atexit, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ARG = sys.argv[1:]; sys.argv[1:] = ARG[:1] or ["90"]
sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); sys.path.insert(0, str(D))
import scan
import vbcount as V
MAKE = scan.CODE.split('print("RES')[0] + r'''
q = at & (~I | (up - lo > 1.5)); t = c[q].max(); J = np.where(q & (c >= t * (1 - 1e-6)))[0]
g = highspy.Highs(); g.setOptionValue("output_flag", False); g.readModel(sys.argv[1]); g.writeModel(sys.argv[3])
for j in J: g.changeColBounds(int(j), float(lo[j]), float(lo[j]))
g.writeModel(sys.argv[4]); print("RES " + json.dumps(dict(fixed=len(J), cost=float(t), at=int(q.sum()), classes=int(len(np.unique(np.round(c[q], 6)))))))
'''
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow pen tier\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    WT = V.ROOT.parent / "es_gapnow"; W = V.FULL / "tier"; W.mkdir(exist_ok=True); O = D / "res_tier.jsonl"; TL = 120
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
    done = {json.loads(l)["problem"] for l in open(O)} if O.exists() else set()
    S = [r for r in map(json.loads, open(D / "scan.jsonl")) if r["r"].get("at_cont", 0) + r["r"].get("at_genint", 0) >= 4]
    # 費用の段が多い (段の差がある) 問題から
    S.sort(key=lambda r: -max(r["r"]["costs"]) / max(min(r["r"]["costs"]), 1e-9)); T = [r for r in S if r["problem"] not in done and (len(ARG) < 2 or r["problem"] in ARG[1:])]; n = 0
    for r in T:
        if time.time() - V.T0 > V.MIN * 60: break
        p = r["problem"]; rec = dict(problem=p, set=r["set"], best=r["best"], gap600=r["gap"]); F = {a: W / f"{p}_{a}.mps" for a in ("org", "top")}
        try:
            m, tmp = V.fetch(p); q = subprocess.run([sys.executable, "-c", MAKE, str(m), str(r["bad"]), str(F["org"]), str(F["top"])], capture_output=True, text=True, timeout=600, env=dict(os.environ, OPENBLAS_NUM_THREADS="1"), cwd="/")
            if tmp: m.unlink(missing_ok=True)
            rec.update(next(json.loads(l[4:]) for l in q.stdout.splitlines() if l.startswith("RES "))); pr = {}
            for a in F:
                e = W / f"{p}_{a}.err"; pr[a] = (e, subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(F[a]), "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=open(e, "w"), text=True, cwd="/"))
            for a, (e, q) in pr.items():
                so, _ = q.communicate(); x = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {"status": "crash"})
                rec[a] = dict(rc=q.returncode, **{k: x.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first_solution_time", "first_solution_objective")}, inc=re.findall(r"new incumbent (\S+) at node (\d+) \((\S+)s\) \[(.*?)\]", e.read_text(errors="replace"))[-3:])
        except Exception as ex: rec["error"] = repr(ex)[:200]
        for f in F.values(): f.unlink(missing_ok=True)
        with open(O, "a") as f: f.write(json.dumps(rec) + "\n")
        n += 1; print(time.strftime("%H:%M:%S"), p, rec.get("error"), rec.get("fixed"), rec.get("cost"), "best", r["best"], {a: [rec[a][k] for k in ("status", "objective", "time")] for a in F if a in rec}, flush=True)
    print("rest", len(T) - n)
