"""既定 (def) と試作 (fs = ENOMOTO_MIP_FLOWSPLIT=1) の秒を、1 本ずつ交互に比べる (analysis/smallnode_20261228/p58.py をこの比べ用に直したもの)。
PROBS="問題 ..." TH=1 python3 sec.py run <版の python/> <結果.jsonl> <秒> <並び x1,q1,q2> [種]  /  python3 sec.py sum <結果.jsonl> <秒>"""
import json, math, os, random, subprocess, sys
R = "/home/user/enomoto_solver"; PR = os.environ.get("PROBS", "").split(); TH = os.environ.get("TH", "1"); ARMS = {"def": {}, "fs": {"ENOMOTO_MIP_FLOWSPLIT": "1"}}
if sys.argv[1] == "run":
    P, O, TL, QS = sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5].split(","); SEED = sys.argv[6] if len(sys.argv) > 6 else "1"
    done = {(d["p"], d["q"], d["arm"], d["tl"]) for d in map(json.loads, open(O))} if os.path.exists(O) else set()
    for iq, q in enumerate(QS):
        for i, p in enumerate(PR):
            for a in (("def", "fs") if (i + iq + int(SEED) - 1) % 2 else ("fs", "def")):
                if (p, q, a, TL) in done: continue
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=P, ENOMOTO_T_MIP_SEED=SEED, **ARMS[a])
                if q != "x1": env["ENOMOTO_MIP_REORDER"] = "0"  # 既定の h は q1・q2 を同じ並びへ戻すので、並べ替えの走では両腕とも切る
                f = f"{R}/.miplib_cache/{p}{'' if q == 'x1' else '__' + q}.mps"
                r = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", str(TL), "--threads", TH], env=env, capture_output=True, text=True, cwd="/")
                d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-400:]})
                x = dict(p=p, q=q, seed=SEED, arm=a, tl=TL, status=d.get("status"), time=d.get("time"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), err=d.get("err"))
                open(O, "a").write(json.dumps(x, ensure_ascii=False) + "\n"); print(p, q, a, x["status"], x["time"], x["nodes"], flush=True)
    print("RUNDONE")
else:
    TL = float(sys.argv[3]); D = {}
    for l in (l for f in sys.argv[2].split(",") for l in open(f)):
        d = json.loads(l)
        if d.get("seed", "1") != "1": d["q"] += ".s" + d["seed"]
        if d["tl"] == TL: D[d["p"], d["q"], d["arm"]] = d
        if d["status"] not in ("optimal", "time_limit"): print("異常", d)
    t = lambda d: min(d["time"], TL) if d["status"] == "optimal" else TL
    K = [(p, q) for p, q, a in D if a == "def" and (p, q, "fs") in D]; L = {}
    for p, q in K: L.setdefault(p, {})[q] = math.log((t(D[p, q, "fs"]) + 10) / (t(D[p, q, "def"]) + 10))
    for p in L:
        z = [d["obj"] for (pp, _, _), d in D.items() if pp == p and d["status"] == "optimal"]
        if z and max(z) - min(z) > 1e-4 * max(1, abs(z[0])): print("目的値の食い違い", p, z)
    g = lambda v: math.exp(sum(v) / len(v)); n = lambda k, a: sum(D[p, q, a]["status"] == "optimal" for p, q in k)
    for s in sorted({q for _, q in K}) + ["全部"]:
        k = [x for x in K if s in ("全部", x[1])]; same = sum(D[p, q, "def"]["nodes"] == D[p, q, "fs"]["nodes"] for p, q in k if D[p, q, "def"]["status"] == "optimal")
        print(s, len(k), "組 比 %.3f" % g([L[p][q] for p, q in k]), "解けた", n(k, "def"), "→", n(k, "fs"), "ノード数が同じ", same)
    m = [list(v.values()) for v in L.values()]; r = random.Random(1); b = sorted(g(sum((r.choice(m) for _ in m), [])) for _ in range(4000)); print("95%% [%.3f, %.3f]" % (b[100], b[3899]))
    w = sorted((sum(v.values()) / len(v), p) for p, v in L.items())
    for x, p in w[:6] + w[-8:]: print("  %-22s %.2f" % (p, math.exp(x)), " ".join(f"{q}:{t(D[p,q,'def']):.1f}→{t(D[p,q,'fm']):.1f}" for q in L[p]))
