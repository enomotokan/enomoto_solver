"""組 A・B を決める: python3 pick.py → groups.json。COPT の秒は copt_12threads.res (plato.asu.edu、先頭の列)、当方は rel240g の 4T・1e-4・2 並び (測り直し res_fix があれば差し替え)。
A: COPT <= 60 秒、B: 60 < COPT <= 600 秒。どちらも当方が 2 並びのどちらかで解けなかった問題。実行不能 (solu が inf) は除く。B は乱数 (種 20261231) で 24 問。"""
import glob, json, random
from pathlib import Path
D = Path(__file__).resolve().parent; G = D.parent / "rel240g_20261228"
C = {}
for l in open(D / "copt_12threads.res"):
    t = l.split()
    if l.startswith("p_") and len(t) > 1: C[t[0][2:]] = float(t[1]) if t[1].replace(".", "").isdigit() else None
R = {}
for pat in ("res_s[0-9]*.jsonl", "res_fix_s*.jsonl"):
    for f in sorted(glob.glob(str(G / pat))):
        for r in map(json.loads, open(f)):
            if r["solver"] == "ours" and r["th"] == 4 and r["gap"] == 1e-4: R[r["problem"], r["perm"]] = r
S = {p: v["value"] for p, v in json.load(open(G / "solu.json")).items() if v["kind"] in ("opt", "best")}  # 実行不能は値なし
ok = lambda r: r["status"] in ("optimal", "infeasible")
ps = sorted({k[0] for k in R}); miss = [p for p in ps if p not in C]
ns = [p for p in ps if C.get(p) is not None and not all(ok(R[p, q]) for q in (0, 240) if (p, q) in R)]
inf = [p for p in ns if not isinstance(S.get(p), (int, float)) or abs(S[p]) > 1e29]
A0 = [p for p in ns if C[p] <= 60]; B0 = [p for p in ns if 60 < C[p] <= 600]
A = [p for p in A0 if p not in inf]; Bp = [p for p in B0 if p not in inf]
B = sorted(random.Random(20261231).sample(Bp, 24))
info = {p: dict(copt=C[p], opt=S[p], old=[(R[p, q]["status"], round(R[p, q].get("time") or -1, 1), R[p, q].get("objective"), R[p, q].get("bound")) for q in (0, 240) if (p, q) in R]) for p in A + Bp}
json.dump(dict(A=A, B=B, B_pool=Bp, infeasible=inf, info=info), open(D / "groups.json", "w"), indent=0, ensure_ascii=False)
print("問題", len(ps), "表に無い", miss, "\nA", len(A0), "→", len(A), "/ B", len(B0), "→", len(Bp), "/ 実行不能など", inf)
for g, L in (("A", A), ("B", B)):
    print(g); [print(" ", p, int(C[p]), S[p], [(a[0][:4], a[1]) for a in info[p]["old"]]) for p in L]
