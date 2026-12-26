"""def・cnt・alns の比べ。python3 tab.py res.jsonl。同じ (問題, 種) で def と札の両方があるもの + 1 と置いた組 (same.json)"""
import json, math, sys
D = {}
for r in map(json.loads, open(sys.argv[1])): D[(r["tag"], r["problem"], r["seed"], r["nt"])] = r["result"]
S = {(t, p, s, n) for p, s, n, t in map(tuple, json.load(open("same.json")))}
R9 = {"30n20b8", "neos-1223462", "neos-3083819-nubu", "neos-5178119-nalagi", "neos-826650", "neos-827175", "ns1116954", "s250r10", "supportcase18"}
grp = lambda p: "自作 bp00-29" if p[:2] == "bp" and p[2:] < "30" else "自作 bp30-59" if p[:2] == "bp" else "実 9 問" if p in R9 else "240 の残り"
DT = {(r["problem"], r["cnt"]): r["det"] or "" for f in ("det_bp.jsonl", "det240.jsonl") for r in map(json.loads, open(f))}; DT["bp20", 1] = "fire ?"
moved = lambda t, p: DT[p, 0] != DT[p, 1] if t == "cnt" else DT.get((p, 0), "").startswith("fire")
def ci(L):
    m = sum(L) / len(L); s = 1.96 * (sum((x - m) ** 2 for x in L) / max(len(L) - 1, 1) / len(L)) ** .5; return f"{math.exp(m):.3f} ({math.exp(m - s):.3f}〜{math.exp(m + s):.3f})"
for nt in (1, 4):
    for g in ("自作 bp00-29", "自作 bp30-59", "実 9 問", "240 の残り"):
        for t in ("cnt", "alns"):
            for sd in sorted({k[2] for k in D if k[3] == nt and grp(k[1]) == g}):
                L = []; a1 = b1 = up = dn = same = nosol_a = nosol_b = 0
                for (tg, p, s, n), a in D.items():
                    if tg != "def" or n != nt or s != sd or grp(p) != g: continue
                    b = D.get((t, p, s, n))
                    if b is None:
                        if (t, p, s, n) not in S: continue
                        b = a; same += 1
                    if "time" not in a or "time" not in b: print("!!", t, p, s, n, a.get("status"), b.get("status"), (b.get("err") or a.get("err") or "")[-80:]); continue
                    L.append(math.log((b["time"] + 10) / (a["time"] + 10))); a1 += a["status"] == "optimal"; b1 += b["status"] == "optimal"
                    oa, ob = a.get("objective"), b.get("objective"); nosol_a += oa is None; nosol_b += ob is None
                    if oa is None or ob is None: d = 0 if oa == ob else (-1 if oa is None else 1)
                    else: d = (ob > oa + 1e-6 * max(1, abs(oa))) - (ob < oa - 1e-6 * max(1, abs(oa)))
                    up += d > 0; dn += d < 0
                    if b is not a and not moved(t, p) and nt == 1:  # 道筋が同じはずの確かめ
                        q = [(x.get("status"), x.get("objective"), x.get("nodes")) for x in (a, b)]
                        print("   確かめ", t, p, "一致" if q[0] == q[1] else "時間切れ・値同じ" if q[0][:2] == q[1][:2] != "optimal" and q[0][0] != "optimal" else f"違う {q}")
                    if abs(L[-1]) > math.log(1.2) or d: print("  ", t, nt, "T", p, s, a["status"][:4], oa, round(a["time"], 1), "→", b["status"][:4], ob, round(b["time"], 1))
                if L: print(f"## {nt}T {g} {t} 種 {sd}: {len(L)} 組 (1 と置いた {same}) 比 {ci(L)} 解けた {a1}→{b1} 目的値 小さい {dn} 大きい {up} 解なし {nosol_a}→{nosol_b}")
