"""new4t.txt・new1t.txt・bp59 の集計: 問題ごとの TAINTANA / 切 の (秒+1) の比 (種ごとの対数の平均と t 区間)、1T はノード数の違う組も。python newsum.py"""
import json, math, collections, os
W = os.path.dirname(os.path.abspath(__file__))
T = {2: 12.71, 3: 4.303, 4: 3.182, 5: 2.776, 10: 2.262, 29: 2.045, 26: 2.056}
def rd(f, key=None):
    d = collections.defaultdict(dict)
    for l in open(f):
        a = l.split(" ", 1)[0]
        if key and a not in key: continue
        j = json.loads(l[l.index("{"):l.index("}") + 1]); d[j.get("name", "bp59")][j["seed"], a] = j
    return d
gm = lambda x: math.exp(sum(map(math.log, x)) / len(x))
def ci(l):
    n = len(l); m = sum(l) / n; s = math.sqrt(sum((x - m) ** 2 for x in l) / (n - 1)) if n > 1 else 0
    t = T.get(n, 2.0) * s / math.sqrt(n); return f"{math.exp(m):.3f} [{math.exp(m - t):.3f}, {math.exp(m + t):.3f}]"
def show(f, z, a, key=None):
    print("#", f); allm = []; same = tot = 0
    for n, v in rd(f"{W}/{f}", key).items():
        S = sorted({s for s, _ in v}, key=int); P = [(s, v[s, z], v[s, a]) for s in S if (s, z) in v and (s, a) in v]
        l = [math.log((y["time"] + 1) / (x["time"] + 1)) for _, x, y in P]; allm.append(sum(l) / len(l)); tot += len(P)
        same += sum(x["nodes"] == y["nodes"] for _, x, y in P)
        bad = [(s, x["status"], y["status"], x["obj"], y["obj"]) for s, x, y in P if x["status"] != "optimal" or y["status"] != "optimal" or abs(x["obj"] - y["obj"]) > 1e-6 * max(1, abs(x["obj"]))]
        print(f"{n:22} n={len(P)} 切 {gm([x['time'] for _, x, _ in P]):.1f} A {gm([y['time'] for *_, y in P]):.1f} 比 {ci(l)} 遅い種 {sum(q > 0 for q in l)}/{len(l)}", "ノード違い " + str([(s, x["nodes"], y["nodes"], x["time"], y["time"]) for s, x, y in P if x["nodes"] != y["nodes"]]) if "1t" in f else "", "!!" + str(bad) if bad else "")
    if len(allm) > 1: print("問題ごとの平均の幾何平均", ci(allm), "ノード一致", same, "/", tot)
show("new4t.txt", "a0", "aA"); show("new1t.txt", "a0", "aA"); show("../bp59_20261225/res.txt", "tip0", "tipA", ("tip0", "tipA"))
