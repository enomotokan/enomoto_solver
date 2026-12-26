"""TREERENT の 3 腕の表 (腕は sc7・fx が def・rent・rentnw、nx・f2 が def・rentnw・rentg、f3・n3・sat が def・rentg)。python3 tab_rent.py res_rent.jsonl: 秒 / ノード (再スタート、うち TREERENT が通した回数)、比は (秒 + 10) の既定との比。"""
import gzip, json, math, re, sys, collections
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); m = re.match(r"(def|rentnw|rentg|rent)(sc7|fx|nx|f2|f3|n3|sat)_t(\d)$", r["tag"]); R[m[2], r["threads"], r["problem"], r["seed"], m[1]] = r
G = collections.defaultdict(list)
AR = {"sc7": ("def", "rent", "rentnw"), "fx": ("def", "rent", "rentnw"), "f3": ("def", "rentg"), "n3": ("def", "rentg"), "sat": ("def", "rentg")}
for k in sorted({k[:4] for k in R}):
    A = AR.get(k[0], ("def", "rentnw", "rentg"))
    if not all(k + (a,) in R for a in A) : print(*k, "そろっていない"); continue
    o = []
    for a in A:
        r = R[k + (a,)]; x = r["result"]; th = r["threads"]
        t = gzip.open(f"logs_rent/{r['tag']}_{k[2]}_s{k[3]}{'' if th == 1 else '_t4'}_ours.log.gz", "rt").read()
        o.append(f"{x['time']:6.1f}{'' if x['status'] == 'optimal' else '*'}/{x['nodes']} ({len(re.findall(r'^MIP: restart [0-9]+ [(]', t, re.M))},{len(re.findall(r'TREERENT.*restart true', t))})" + ("" if x["status"] == "optimal" else f" [{x['objective']:.4g},{x['bound']:.4g}]"))
        if a != "def": q = math.log((x["time"] + 10) / (R[k + ("def",)]["result"]["time"] + 10)); G[k[0], k[1], a].append(q); G[k[0], k[1], k[2], a].append(q); o[-1] += f" {math.exp(q):.3f}"
    print(*k, "|", " | ".join(o))
for k, v in sorted(G.items(), key=str): print(*k, f"{math.exp(sum(v) / len(v)):.3f} n={len(v)}")
