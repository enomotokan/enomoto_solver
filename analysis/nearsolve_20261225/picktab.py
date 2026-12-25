"""PATHPICK の 3 腕の比べの集計: python3 picktab.py <run.py の出力.jsonl> [腕,腕,... (既定 def,pk,pknc)]
比は (秒+10) の幾何平均 (時間切れは制限の秒)、bootstrap 95% 区間。mc11・timtab1・noswot・10teams は比から抜く。3 腕がそろった問題だけ。"""
import json, math, random, sys
D = {}; TL = 0
for r in map(json.loads, open(sys.argv[1])): D.setdefault(r["p"], {})[r["arm"]] = r["result"]; TL = r["tl"]
OK = ("optimal", "infeasible"); EX = ("mc11", "timtab1", "noswot", "10teams"); ARMS = tuple(sys.argv[2].split(",")) if len(sys.argv) > 2 else ("def", "pk", "pknc")
D = {p: d for p, d in D.items() if all(a in d for a in ARMS)}
sec = lambda x: min(x["time"], TL) if x["status"] in OK else TL
print(f"そろった問題 {len(D)}、解けた数:", {a: sum(d[a]["status"] in OK for d in D.values()) for a in ARMS})
bad = [(p, a, d[a]["status"]) for p, d in D.items() for a in ARMS if d[a]["status"] not in (*OK, "time_limit")]
for p, d in D.items():
    v = [d[a]["objective"] for a in ARMS if d[a]["status"] == "optimal"]
    if v and max(v) - min(v) > 1e-6 * max(1, abs(v[0])) or len({d[a]["status"] for a in ARMS if d[a]["status"] in OK}) > 1: bad.append((p, "答えの食い違い", v))
print("異常:", bad or "なし")
for a, b in [(ARMS[j], ARMS[i]) for i in range(len(ARMS)) for j in range(i + 1, len(ARMS))]:
    for name, F in (("全部", lambda p, d: True), ("どちらかが解けた", lambda p, d: any(d[x]["status"] in OK for x in (a, b)))):
        L = [math.log((sec(d[a]) + 10) / (sec(d[b]) + 10)) for p, d in D.items() if p not in EX and F(p, d)]
        if not L: continue
        R = random.Random(0); B = sorted(sum(R.choices(L, k=len(L))) / len(L) for _ in range(4000))
        print(f"{a}/{b} {name} (n={len(L)}): {math.exp(sum(L)/len(L)):.3f} [{math.exp(B[100]):.3f}, {math.exp(B[3899]):.3f}]")
print(f"{'問題':24s}" + "".join(f"{a:>10s}{'ノード':>9s}" for a in ARMS))
for p, d in sorted(D.items(), key=lambda x: -abs(math.log((sec(x[1][ARMS[1]]) + 10) / (sec(x[1][ARMS[0]]) + 10)))):
    print(f"{p:24s}" + "".join(f"{(format(d[a]['time'], '.1f') if d[a]['status'] in OK else 'TL'):>10s}{str(d[a].get('nodes')):>9s}" for a in ARMS))
