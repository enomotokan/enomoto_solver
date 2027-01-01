"""13 節の計測 (4T・直列): BT_PKG=版 python3 ut4.py 出力.jsonl 組 [分]  (あるものは飛ばす。分を過ぎたら次を始めない)
組: a (18 問 × 種 7・8 × off・1・off2) / b (P58 × x1・q1・q2 × off・1) / c (見ていない 24 問、種 7、off・1・off2) / b2 (b で試しが動いた 32 問 × q3〜q5 × off・1・off2) / c2 (c の 24 問 × q3・q4 × off・1・off2) / one:問題,.. (札だけの試し運転、種 1。UT_TL で秒)"""
import json, os, random, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"; PERM = Path(os.environ.get("BT_PERM", "/nonexistent"))
sys.path.insert(0, str(D.parent / "binpackcut_20261229")); from run_opt import opt
out, what, mins = D / sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 110.0; PKG = Path(os.environ["BT_PKG"]); TL = os.environ.get("UT_TL", "300")
S = json.loads((D / "sets.json").read_text()); rd = lambda f: [json.loads(l) for l in open(D / f)] if (D / f).exists() else []
WIN = [r["problem"] for r in rd("ser.jsonl") if r.get("win")]; INF = {l.split()[1] for l in open(D.parents[1] / "scripts/miplib2017-v31.solu") if l.startswith("=inf=")}
arms = lambda i: [("off", "1", "off2"), ("1", "off2", "off"), ("off2", "off", "1")][i % 3]   # 順の偏りを消すため、組ごとに回す
if what == "a": J = [(n, "q0", s, a) for s in (7, 8) for i, n in enumerate(WIN) for a in arms(i + s)]
elif what == "b": J = [(n, x, 7, a) for k, x in enumerate(("x1", "q1", "q2")) for i, n in enumerate(S["p58"]) for a in (("off", "1") if (i + k) % 2 else ("1", "off"))]
elif what == "c": J = [(n, "q0", 7, a) for i, n in enumerate(json.loads((D / "ut4_c.json").read_text())) for a in arms(i)]
elif what in ("b2", "c2"): J = [(n, x, 7, a) for k, x in enumerate(("q3", "q4", "q5")[:3 if what == "b2" else 2]) for i, n in enumerate(json.loads((D / ("ut4_b2.json" if what == "b2" else "ut4_c.json")).read_text())) for a in arms(i + k)]
else: J = [(n, "q0", 1, "1") for n in what[4:].split(",")]
done = {(r["problem"], r["perm"], r["seed"], r["arm"]) for r in rd(sys.argv[1])}; T0 = time.time(); M = D.parents[1] / ".git/measuring"; M.write_text(f"pid {os.getpid()}\nwhat ut4 {what}\n"); left = 0
try:
    for n, x, s, a in J:
        if (n, x, s, a) in done: continue
        if time.time() - T0 > 60 * mins: left += 1; continue
        f = PERM / f"{n}__{x}.mps" if x not in ("x1", "q0") else C / f"{n}.mps"
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=str(PKG), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1")
        if x != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
        if a == "1": env["ENOMOTO_MIP_UTRY"] = "1"
        p = subprocess.Popen([sys.executable, str(D / "worker4.py"), str(f), TL, "-", "-"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace"); keep, pan, tree = [], 0, None
        for l in p.stderr:
            pan += "panicked" in l
            if "MIP: UTRY:" in l: keep.append(l.rstrip())
            q = re.search(r"tree search with (\d+) threads \(([\d.]+)s", l)
            if q and tree is None: tree = [int(q[1]), float(q[2])]
        so = p.stdout.read(); p.wait()
        try: r = json.loads(so.splitlines()[-1])
        except Exception: r = dict(status=f"crash rc {p.returncode}", objective=None, bound=None, nodes=None, time=None)
        T = [re.search(r"-> (no proof|proved|stopped) at stage (.), work ([\d.]+) \(([\d.]+)s\)", l) for l in keep]; T = [[t[1], t[2], float(t[3]), float(t[4])] for t in T if t]
        o = opt(n); r = dict(problem=n, perm=x, seed=s, arm=a, **r, tries=len(T), hits=sum(t[0] == "proved" for t in T), secs=round(sum(t[3] for t in T), 1), first=T[:1], tree=tree, panic=pan, opt=o)
        tol = lambda v: 1.01e-4 * max(1, abs(v)); sg = -1 if r["bound"] is not None and r["objective"] is not None and r["bound"] > r["objective"] + tol(r["objective"]) else 1
        if r["status"] == "optimal" and o is not None and abs(r["objective"] - o) > tol(o) or r["status"] == "infeasible" and n not in INF or o is not None and r["bound"] is not None and r["objective"] is not None and sg * (r["bound"] - o) > tol(o): r["WRONG"] = True
        if keep: g = D / "log/ut4"; g.mkdir(parents=True, exist_ok=True); (g / f"{n}_{x}_s{s}_{a}.txt").write_text("\n".join(l[:420] for l in keep[:200]) + "\n" + so)
        open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
        print(time.strftime("%H:%M"), n, x, s, a, r["status"], r["time"], "下界", r["bound"], "解", r["objective"], "最適", o, "試し", r["tries"], "当", r["hits"], "秒", r["secs"], "木", tree, "**誤り**" if "WRONG" in r else "", "**panic**" if pan else "", flush=True)
        if "WRONG" in r: print("誤りで止めた"); break
finally: M.unlink(missing_ok=True)
print("残り", left)
