# P58 600 秒 (既定と ab、または既定と abc) の集計。python3 sum_p58.py res_p58_s0.jsonl res_p58_s1.jsonl
import json, sys, math
CUT = ["neos-911970", "mik-250-20-75-4", "noswot", "timtab1", "pk1", "neos5", "neos-860300", "nw04", "misc07", "binkar10_1"]
for f in sys.argv[1:]:
    R = {}
    for l in open(f):
        r = json.loads(l); R[(r["problem"], r["cfg"].split("_")[0])] = r
    th = json.loads(open(f).readline())["cfg"].split("_")[1]
    ps = sorted({p for p, _ in R})
    X = sorted({a for _, a in R} - {"def"})[0]
    print(f"== {th} ({f}) {len(ps)} 問、既定 と {X}")
    def t(r):
        s = r["result"]["status"]; return min(r["result"]["time"], 600) if s == "optimal" else 600.0
    for a in ["def", X]:
        st = {}
        for p in ps: s = R[(p, a)]["result"]["status"]; st[s] = st.get(s, 0) + 1
        sg = math.exp(sum(math.log(t(R[(p, a)]) + 10) for p in ps) / len(ps)) - 10
        print(f"  {a}: {st} sgm10 {sg:.1f}")
    both = [p for p in ps if R[(p, 'def')]["result"]["status"] == "optimal" and R[(p, X)]["result"]["status"] == "optimal"]
    bad = [p for p in both if abs(R[(p, 'def')]["result"]["objective"] - R[(p, X)]["result"]["objective"]) > 1e-6 * max(1, abs(R[(p, 'def')]["result"]["objective"]))]
    print("  両方最適", len(both), "目的値ずれ", bad)
    print("  速さ (両方最適、10 秒超): 腕/def 比 <0.8:", sum(1 for p in both if max(t(R[(p,'def')]), t(R[(p,X)])) > 10 and t(R[(p,X)]) < 0.8 * t(R[(p,'def')])), " >1.25:", sum(1 for p in both if max(t(R[(p,'def')]), t(R[(p,X)])) > 10 and t(R[(p,X)]) > 1.25 * t(R[(p,'def')])))
    for p in ps:
        d, b = R[(p, 'def')]["result"], R[(p, X)]["result"]
        if d["status"] != b["status"] or max(t(R[(p,'def')]), t(R[(p,X)])) > 10:
            rel = "" if not (d["status"] == "optimal" and b["status"] == "optimal") else f"比 {t(R[(p,X)])/max(t(R[(p,'def')]),1e-9):.2f}"
            print(f"   {p:22s} def {d['status'][:4]} {t(R[(p,'def')]):6.1f} 界 {d['bound']:.6g} / {X} {b['status'][:4]} {t(R[(p,X)]):6.1f} 界 {b['bound']:.6g} {rel}")
    print(f"  カット頼り: 根の界・終わりの界 (def → {X})")
    for p in CUT:
        if (p, 'def') not in R: continue
        d, b = R[(p, 'def')]["result"], R[(p, X)]["result"]
        print(f"   {p:18s} 根 {d['root_bound']:.6g} → {b['root_bound']:.6g}  終 {d['status'][:4]} {d['bound']:.6g} {t(R[(p,'def')]):.1f}s → {b['status'][:4]} {b['bound']:.6g} {t(R[(p,X)]):.1f}s")
