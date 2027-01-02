"""秒の計測: 1 本ずつ直列。同じ (問題, 並び) の腕は続けて回し、順は組ごとに乱数で入れ替える (乱数の種は問題と並びで決まる)。計測中の印を置く。
python3 ab.py run <版の python/> <結果.jsonl> <秒> <スレッド> <組の JSON: [[問題, 並び, [腕,..]], ..]> [止める時間 (分)]
  並びは x1 か qN。qN は analysis/frac_20261226/permute_mps.py で /home/user/mps_perm に作り、全部の腕で ENOMOTO_MIP_REORDER=0
python3 ab.py sum <結果.jsonl> <秒> [solu の突き合わせも出す]"""
import json, math, os, random, re, subprocess, sys, time
from arms import env_of
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(H)); MPS = "/home/user/mps_bench/"; PERM = "/home/user/mps_perm/"
def load(f): return [json.loads(l) for l in open(f)] if os.path.exists(f) else []
def mps(p, q):
    if q == "x1": return MPS + p + ".mps"
    f = f"{PERM}{p}__{q}.mps"; os.makedirs(PERM, exist_ok=True)
    if not os.path.exists(f):
        subprocess.run([sys.executable, "-I", f"{R}/analysis/frac_20261226/permute_mps.py", MPS + p + ".mps", f + ".tmp", q[1:]], check=True); os.rename(f + ".tmp", f)
    return f
def one(V, p, q, arm, tl, T, seed="1"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=V, ENOMOTO_T_MIP_SEED=seed, **env_of(arm))
    if q != "x1": env["ENOMOTO_MIP_REORDER"] = "0"
    f = mps(p, q); t = time.time()
    try:
        r = subprocess.run([sys.executable, f"{R}/analysis/rel240g_20261228/worker.py", "ours", f, str(tl), str(T), "1e-4"], env=env, capture_output=True, text=True, cwd="/", timeout=tl * 2 + 300)
        d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-300:], "rc": r.returncode})
    except subprocess.TimeoutExpired: d = {"status": "hang"}
    return dict(p=p, q=q, arm=arm, T=T, tl=tl, seed=seed, wall=round(time.time() - t, 2), **d)
def sec(d, tl): return min(d["time"], tl) if d["status"] in ("optimal", "infeasible") else tl
def solved(d): return d["status"] in ("optimal", "infeasible")
def sense(ds):   # 最小化 1、最大化 -1。下界と目的値が離れた走から決める (全部同じなら 0 = 比べない)
    for d in ds:
        v, b = d.get("objective"), d.get("bound")
        if v is not None and b is not None and abs(v - b) > 1e-6 * max(1, abs(v)): return 1 if b < v else -1
    return 0
def better(s, a, b, rel=1e-4):   # 値 a が b より良い 1、悪い -1、同じ 0。s = 小さいほど良いとき 1。None は「ない」で最も悪い
    if a is None or b is None: return (a is not None) - (b is not None)
    return 0 if abs(a - b) <= rel * max(1, abs(a), abs(b)) else (1 if s * (b - a) > 0 else -1)
if __name__ == "__main__" and sys.argv[1] == "run":
    V, O, TL, T, JB = sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5]), json.load(open(sys.argv[6])); END = time.time() + 60 * float(sys.argv[7] if len(sys.argv) > 7 else 1e9)
    for p, q, _ in JB: mps(p, q)   # 並べ替えの書き出しは計測の前に済ませる
    mark = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, cwd=R).stdout.strip() + "/measuring"
    open(mark, "w").write(f"pid {os.getpid()}\nwhat smallwins {os.path.basename(O)}\n")
    done = {(d["p"], d["q"], d["arm"]) for d in load(O)}
    try:
        for p, q, arms in JB:
            a = list(arms); random.Random(f"{p}:{q}:{T}").shuffle(a)
            if all((p, q, x) in done for x in a): continue
            if time.time() > END: print("STOP (時間)"); break
            for x in a:
                if (p, q, x) in done: continue
                if time.time() > END: break   # 組の途中でも止める (次に同じ命令で、同じ順の続きから)
                d = one(V, p, q, x, TL, T); open(O, "a").write(json.dumps(d, ensure_ascii=False) + "\n"); print(p, q, x, d["status"], d.get("time"), d.get("nodes"), flush=True)
        else: print("RUNDONE")
    finally: os.remove(mark)
elif __name__ == "__main__":
    TL = float(sys.argv[3]); D = {(d["p"], d["q"], d["arm"]): d for d in load(sys.argv[2])}; S = json.load(open(R + "/analysis/rel240g_20261228/solu.json")); bad = 0
    for k, d in D.items():
        if d["status"] not in ("optimal", "time_limit", "infeasible"): print("異常", k, d["status"], d.get("err", "")[-120:])
        s = S.get(k[0]); v = d.get("objective")
        if d["status"] == "optimal" and s and s["kind"] == "opt" and abs(v - s["value"]) > 2e-4 * max(1, abs(s["value"])): print("最適値と違う", k, v, s["value"]); bad += 1
    print("走", len(D), "食い違い", bad); arms = sorted({a for _, _, a in D} - {"def"}); g = lambda v: math.exp(sum(v) / len(v))
    for a in arms:
        L = {}
        for p, q, x in D:
            if x == a and (p, q, "def") in D: L.setdefault(p, {})[q] = math.log((sec(D[p, q, a], TL) + 10) / (sec(D[p, q, "def"], TL) + 10))
        K = [(p, q) for p in L for q in L[p]]; r = random.Random(1); m = [list(v.values()) for v in L.values()]
        b = sorted(g(sum((r.choice(m) for _ in m), [])) for _ in range(2000)); qs = sorted({q for _, q in K})
        print(a, len(K), "組 %.3f [%.3f, %.3f]" % (g([L[p][q] for p, q in K]), b[50], b[1949]), " ".join("%s %.3f" % (q, g([L[p][z] for p, z in K if z == q])) for q in qs), "解けた", sum(solved(D[p, q, "def"]) for p, q in K), "→", sum(solved(D[p, q, a]) for p, q in K))
        ob = [0, 0]; bd = [0, 0]   # 解・下界の 良・悪 (少なくとも片方が解けなかった組だけ。相対 1e-4 を超える差を数える)
        for p, q in K:
            x, y = D[p, q, a], D[p, q, "def"]; s = sense([d for k, d in D.items() if k[0] == p])
            if s == 0 or (solved(x) and solved(y)): continue
            for c, key, sg in ((ob, "objective", s), (bd, "bound", -s)):
                z = better(sg, x.get(key), y.get(key)); c[0] += z > 0; c[1] += z < 0
        print("    解 良%d 悪%d 下界 良%d 悪%d" % (*ob, *bd))
        w = sorted((sum(v.values()) / len(v), p) for p, v in L.items())
        print("   ", " ".join(f"{p} {math.exp(x):.2f}" for x, p in w[:4]), "…", " ".join(f"{p} {math.exp(x):.2f}" for x, p in w[-5:]))
