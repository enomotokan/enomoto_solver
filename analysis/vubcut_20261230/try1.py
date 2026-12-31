"""8 節の数え: python3 -B try1.py <python/ の置き場> → try1.jsonl (続きから)。1T・根だけ・4 本並列。sum を付けると集計だけ"""
import concurrent.futures as cf, json, math, os, re, subprocess, sys
R = "/home/user/enomoto_solver"; C = R + "/.miplib_cache/"; D = os.path.dirname(os.path.abspath(__file__)); OUT = D + "/try1.jsonl"
rd = lambda f: [json.loads(l) for l in open(D + "/" + f)]
P58 = {(d["p"], d["v"], d["s"], d["a"]): d for d in rd("p58_t1.jsonl")}; SEC = {(d["p"], d["v"], d["s"], d["a"]): d for d in rd("sec_t1.jsonl")}
K58 = sorted({k[:3] for k in P58}); KSEC = sorted({k[:3] for k in SEC})
def run(p, v, s, a, k):
    e = {x: y for x, y in os.environ.items() if not x.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=sys.argv[1], OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SEPSTAT="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_T_MIP_CUT_ROUNDS=str(k))
    if v != "x1": e["ENOMOTO_MIP_REORDER"] = "0"
    if a != "-": e["ENOMOTO_MIP_VBCUT"] = a
    try: t = subprocess.run([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", C + (f"{p}.mps" if v == "x1" else f"perm_p58/{p}_{v}.mps"), "120", "1", "1e-4"], cwd="/", env=e, capture_output=True, text=True, timeout=400).stderr
    except subprocess.TimeoutExpired: t = ""
    lp = re.search(r"MIP: root LP (\S+) \(", t); m = re.search(r"SEPLEARN root restarts 0 root: gain (\S+) sep secs \S+ ticks (\d+)", t)
    r = re.findall(r"MIP: cut round (\d+): \d+ cuts .*? obj (\S+) \(", t)
    q = []
    for i, o in r:
        if q and int(i) <= q[-1][0]: break  # 再スタートの後は見ない
        q.append((int(i), float(o)))
    return dict(p=p, v=v, s=s, a=a, k=k, lp=float(lp[1]) if lp else None, obj=q, gain=float(m[1]) if m else None, tk=int(m[2]) if m else None)
if "sum" not in sys.argv:
    done = {tuple(json.loads(l)[x] for x in "pvsak") for l in open(OUT)} if os.path.exists(OUT) else set()
    J = [(*w, a, k) for w in sorted(set(K58) | set(KSEC)) for a in ("-", "mr") for k in (1, 2) if (*w, a, k) not in done]
    with open(OUT, "a") as f, cf.ThreadPoolExecutor(4) as ex:
        for g in cf.as_completed([ex.submit(run, *j) for j in J]): f.write(json.dumps(g.result()) + "\n"); f.flush()
T = {tuple(d[x] for x in "pvsak"): d for d in rd("try1.jsonl")}
def go(w, k):
    """(続けるか, 既定の値, mr の値, 伸び 2 つ, 手間 2 つ)。どちらかの値がない (カットなしで終わる) なら None"""
    q = [T[(*w, a, k)] for a in ("-", "mr")]
    if any(d["lp"] is None or not d["obj"] or not d["tk"] for d in q): return None
    g = [d["obj"][-1][1] - d["lp"] for d in q]; f = [x / d["tk"] for x, d in zip(g, q)]
    return f[1] >= f[0] * (1 - 1e-12) if f[0] >= 0 else f[1] >= f[0], f, g, [d["tk"] for d in q]
ok = lambda d: d["status"] in ("optimal", "infeasible")
BAD = [("h80x6320d", v, 1) for v in ("x1", "q1", "q2")] + [("drayage-25-23", v, 1) for v in ("x1", "q1")] + [("mc11", v, 1) for v in ("x1", "q1")]
GOOD = [("neos-911970", "x1", 1)] + [(p, "x1", s) for p in ("neos-595904", "neos-4413714-turia", "neos-3627168-kasai") for s in (1, 2)]
for k in (1, 2):
    print(f"## k={k}"); H = {}
    for w, want in [(w, False) for w in BAD] + [(w, True) for w in GOOD]:
        z = go(w, k); H.setdefault(w[0], []).append(z is not None and z[0] == want)
        print("  ", *w, "正解", "続ける" if want else "やめる", "→", "値なし" if z is None else f"{'続ける' if z[0] else 'やめる'} 伸びの比 {z[2][1]/z[2][0] if z[2][0] else float('nan'):.3f} 手間の比 {z[3][1]/z[3][0]:.3f}", "○" if H[w[0]][-1] else "×")
    print("  (a)", sum(2 * sum(h) > len(h) for h in H.values()), "/ 7", {p: f"{sum(h)}/{len(h)}" for p, h in H.items()})
    for name, K, B in (("P58", K58, P58), ("秒 (1) の 19 問", KSEC, SEC)):
        for lab, F in (("そのまま mr", lambda w: True), ("決め方", lambda w: (go(w, k) or [False])[0]), ("界だけ", lambda w: (lambda z: z is not None and z[2][1] >= z[2][0] - 1e-9 * abs(z[2][0]))(go(w, k)))):
            r = [math.log((B[(*w, "mr" if F(w) else "-")]["time"] + 10) / (B[(*w, "-")]["time"] + 10)) for w in K]; m = sum(r) / len(r); h = 1.97 * (sum((x - m) ** 2 for x in r) / len(r) / (len(r) - 1)) ** .5
            c = [(F(w), math.log((B[(*w, "mr")]["time"] + 10) / (B[(*w, "-")]["time"] + 10))) for w in K]
            g, b = -sum(min(x, 0) for _, x in c), sum(max(x, 0) for _, x in c)
            print(f"  {name} {lab}: 続ける {sum(f for f, _ in c)}/{len(K)} 比 {math.exp(m):.3f} [{math.exp(m-h):.3f}, {math.exp(m+h):.3f}] 解けた {sum(ok(B[(*w, '-')]) for w in K)} → {sum(ok(B[(*w, 'mr' if F(w) else '-')]) for w in K)} 残る得 {-sum(min(x,0) for f,x in c if f)/g:.0%} 残る害 {sum(max(x,0) for f,x in c if f)/b:.0%}")
    print("  値なしの組", sum(go(w, k) is None for w in K58), "/ 174")
