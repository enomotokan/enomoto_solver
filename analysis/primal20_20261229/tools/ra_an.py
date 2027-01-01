"""ra_an.py: 線 (a) の読みの補い。1) 判定の物差しの揺れ: 既定の 1 走を試作に見立てて同じ判定をする。2) 木の始まりの時点の暫定解の比べ。3) 手伝いが 0 回の組"""
import re, math, statistics as st, collections, importlib.util, os, sys, json
H = os.path.dirname(os.path.abspath(__file__)); src = open(H + "/ra.py").read(); g = {"__name__": "x", "__file__": H + "/ra.py"}
exec(compile(src[:src.rindex("\nrun(sys.argv[2])")], "ra", "exec"), g); P, S, A, O, judge = g["P"], g["SEEDS"], g["ARMS"], g["O"], g["judge"]
def at_tree(p, s, a):
    v = None
    for l in open(f"{O}/{p}_s{s}_{a}.log"):
        m = re.search(r"new incumbent (\S+) at node", l)
        if m: v = float(m[1])
        if "tree search with" in l: return v
    return v
C = {k: collections.Counter() for k in ("終 on", "終 d1 を見立て", "終 d2 を見立て", "界 on", "界 d1 を見立て", "界 d2 を見立て", "木の始まりの解 on", "木の始まりの解 d1 を見立て", "木の始まりの解 d2 を見立て")}; zero = []; pair = []
for p in P:
    for s in S:
        q = [json.load(open(f"{O}/{p}_s{s}_{a}.json")) for a in A]
        mx = -1 if any(x.get("obj") is not None and x.get("bound") is not None and x["bound"] > x["obj"] + 1e-6 * max(1, abs(x["obj"])) for x in q) else 1
        z = [None if x.get("obj") is None else mx * x["obj"] for x in q]; b = [None if x.get("bound") is None else mx * x["bound"] for x in q]; w = [at_tree(p, s, a) for a in A]
        for k, v, up in (("終", z, False), ("界", b, True), ("木の始まりの解", w, False)):
            C[k + " on"][judge(v[0], v[1], v[2], up)] += 1; C[k + " d1 を見立て"][judge(v[1], v[0], v[2], up)] += 1; C[k + " d2 を見立て"][judge(v[0], v[2], v[1], up)] += 1
        n = sum("ROOTALNS: " in l and " -> " in l and "held" in l for l in open(f"{O}/{p}_s{s}_on.log")); 
        if n == 0: zero.append((p, s, judge(*z, False)))
        T = [x.get("tree") or 300 for x in q]; pair.append((math.log(T[1] / math.sqrt(T[0] * T[2])), abs(math.log(T[0] / T[2]))))
        print(p, s, "終", judge(*z, False), "木の始まりの解", judge(*w, False), w, "回", n)
for k, c in C.items(): print(k, dict(c))
print("手伝い 0 回:", zero); r = [x for x, _ in pair]
print(f"木の始まりの比 幾何 {math.exp(st.mean(r)):.3f} 標準誤差 {st.stdev(r)/len(r)**.5:.3f} (対数) 中央値 {math.exp(st.median(r)):.3f} / 既定どうしのずれの中央値 {math.exp(st.median(y for _, y in pair)):.3f}")
