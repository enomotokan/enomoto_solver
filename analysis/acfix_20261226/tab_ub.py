"""RR2UB の 3 腕 (既定・RR2FIX=Shb・Shb + RR2UB=wr) の表。python3 tab_ub.py res_ub.jsonl: 組ごとに 秒 (再スタートの回数)、秒 + 10 の比 (÷既定)、最後に wr ÷ Shb。"""
import gzip, json, math, re, sys, collections
A = ("defub", "shbub", "shbwrub"); R = {}; G = collections.defaultdict(list)
for l in open(sys.argv[1]):
    r = json.loads(l); a, _ = r["tag"].rsplit("_t", 1); R[r["threads"], r["problem"], r["seed"], a] = r
for k in sorted({k[:3] for k in R}):
    if not all(k + (a,) in R for a in A): print(*k, "そろっていない"); continue
    o = []; T = []
    for a in A:
        r = R[k + (a,)]; x = r["result"]; T.append(x["time"] + 10)
        t = gzip.open(f"logs_ub/{r['tag']}_{k[1]}_s{k[2]}{'' if k[0] == 1 else '_t4'}_ours.log.gz", "rt").read()
        o.append(f"{x['time']:.1f}{'' if x['status'] == 'optimal' else '*'} ({len(re.findall(r'^MIP: restart [0-9]+ [(]', t, re.M))})")
    q = [T[1] / T[0], T[2] / T[0], T[2] / T[1]]
    for g in ((k[0], k[1]), (k[0], "~全体")): G[g].append([math.log(v) for v in q])
    print(*k, "|", " | ".join(o), "|", *(f"{v:.3f}" for v in q))
print("比: Shb/既定  Shb+wr/既定  Shb+wr/Shb")
for g, v in sorted(G.items()): print(*g, *(f"{math.exp(sum(c) / len(c)):.3f}" for c in zip(*v)), f"n={len(v)}")
