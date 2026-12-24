"""根の数えで 3 種とも上がった 13 問と下がった 8 問の木の比べ: python3 tree.py [分=100] → tree.jsonl (続きから)。
1T・300 秒・種 1〜3。同じ (問題, 種) の 2 腕 (def・vb = 両方の試作) を同時に回す (同時に動くのはその 2 本だけ)。秒と手間 (ticks) を残す。
版は ../BUILD (作業木 es_gapnow、診断のパッチなし)。種を外側に回すので、途中でも全問が比べられる。"""
import atexit, json, os, re, subprocess, sys, time
import vbcount as V
UP = "neos-595904 neos-3610173-itata neos-4954672-berkel supportcase40 timtab1CUTS dcmulti drayage-25-32 unitcal_7 neos-3627168-kasai map06 map10 neos-1605061 map16715-04".split()
DOWN = "app1-1 neos-5102383-irwell uccase8 nexp-50-20-4-2 cmflsp50-24-8-8 cmflsp40-24-10-7 neos-3610051-istra uccase9".split()
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow vbcount tree\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    TL = 300; WT = V.ROOT.parent / "es_gapnow"; OUT = V.D / "tree.jsonl"; FULL = V.FULL / "tree"; FULL.mkdir(exist_ok=True)
    env0 = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env0.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1")
    done = {(r["problem"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
    todo = [(p, s) for s in (1, 2, 3) for p in UP + DOWN if (p, s) not in done]; n = 0
    for p, s in todo:
        if time.time() - V.T0 > V.MIN * 60: break
        mps, _ = V.fetch(p); pr = {}
        for a in ("def", "vb"):
            err = FULL / f"{p}_{a}_s{s}.err"
            pr[a] = (err, subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                                           env=dict(env0, ENOMOTO_T_MIP_SEED=str(s), **V.ARMS[a]), stdout=subprocess.PIPE, stderr=open(err, "w"), text=True, cwd="/"))
        rec = dict(problem=p, seed=s, group="up" if p in UP else "down")
        for a, (err, q) in pr.items():
            so, _ = q.communicate(); t = err.read_text(errors="replace")
            res = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {"status": "crash"})
            tk = re.findall(r"^MIP: TICKS cpu (\S+) total (\S+)", t, re.M)
            rec[a] = dict(rc=q.returncode, cpu=float(tk[-1][0]) if tk else None, ticks=float(tk[-1][1]) if tk else None, **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "root_bound")})
        with open(OUT, "a") as f: f.write(json.dumps(rec) + "\n")
        n += 1; print(time.strftime("%H:%M:%S"), p, s, {a: [rec[a][k] for k in ("status", "time", "nodes", "bound")] for a in ("def", "vb")}, flush=True)
    print("rest", len(todo) - n)
