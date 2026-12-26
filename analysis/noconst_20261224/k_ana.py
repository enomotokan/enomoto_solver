"""次の束の候補の 1T の手間の比べ: python3 k_ana.py res_k_t1.jsonl [...]。基準 k0 と両方解けた組で、道筋 (ノード数・手間) が変わった組と比。"""
import collections, gzip, json, math, re, sys
L = "../removeC_20261224/logs/"; R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R[r["problem"], r["seed"], r["tag"]] = r["result"]
def tk(p, s, t):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"{L}{t}_{p}_s{s}.log.gz", "rt", errors="replace").read(), re.M); return int(m[-1]) if m else None
T = {k: tk(k[0], k[1], k[2]) for k in R}
for t in dict.fromkeys(k[2] for k in R):
    if t == "k0": continue
    ks = [(p, s) for p, s, u in R if u == t and (p, s, "k0") in R]; d = []; same = 0; ch = []; bad = []; a = b = 0
    for p, s in ks:
        x, y = R[p, s, "k0"], R[p, s, t]; ox, oy = x["status"] == "optimal", y["status"] == "optimal"; a += ox; b += oy
        if ox and oy:
            if abs(x["objective"] - y["objective"]) > 1e-6 * max(1, abs(x["objective"])): bad.append((p, s))
            if T[p, s, "k0"] and T[p, s, t]:
                q = T[p, s, t] / T[p, s, "k0"]; d.append(math.log(q))
                if x["nodes"] != y["nodes"] or abs(q - 1) > 0.01: ch.append((q, p, s, x["nodes"], y["nodes"]))
        elif ox != oy: ch.append((99 if ox else 0, p, s, x["status"], y["status"]))
    print("%s: %d 組、解けた %d → %d、手間の比 %.3f (両方解けた %d 組)、道筋が変わった %d 組 (%d 問)、値の違い %s" % (t, len(ks), a, b, math.exp(sum(d) / len(d)) if d else 1, len(d), len(ch), len({c[1] for c in ch}), bad or "なし"))
    for c in sorted(ch, reverse=True): print("    %.2f %s 種 %s %s → %s" % c)
