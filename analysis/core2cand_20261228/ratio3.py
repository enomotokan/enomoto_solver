"""3 腕の (秒+10) の比: python3 ratio3.py resN.jsonl 腕 [腕 ...] (既定 def は必ず入れて比べる)。組は (問題, 並び, 種)、95% 区間は組の対数のばらつきから。"""
import collections, gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; f = sys.argv[1]; tags = ["def"] + sys.argv[2:]
R = {(r["problem"], r["seed"], r["tag"]): r for r in map(json.loads, open(D / f))}; T = lambda *k: R[k]["result"]["time"] + 10
def log(p, s, t):
    r = R[p, s, t]; return gzip.open(D / "logs" / f"{Path(f).stem}_{t}_{p}_s{s}_t{r['threads']}_{r['tl']:g}.log.gz", "rt", errors="replace").read()
for p, s in dict.fromkeys(k[:2] for k in R):
    o = []
    for t in tags:
        r = R[p, s, t]["result"]; x = log(p, s, t) if t != "def" else ""; u = re.findall(r"CORE2: end \([\d.]+s\) used ([\d.]+)s", x); w = re.findall(r"root_wait ([\d.]+)s", x)
        o.append(f"{r['time']:.1f}{'' if r['status'] == 'optimal' else '*'}" + (f" ({u[-1]}{' 休み ' + w[-1] if w else ''})" if u else ""))
    v = {round(R[p, s, t]["result"]["objective"] or 0, 4) for t in tags}
    print(f"| {p} | {s} | " + " | ".join(o) + " |" + ("" if len(v) == 1 else f" 値 {v}"))
for i, a in enumerate(tags):
    for b in tags[:i]:
        L = collections.defaultdict(list)
        for p, s in dict.fromkeys(k[:2] for k in R): L[re.sub(r"_q\d$", "", p)].append(math.log(T(p, s, a) / T(p, s, b)))
        al = [x for v in L.values() for x in v]; n = len(al); m = sum(al) / n; e = 2.03 * (sum((x - m) ** 2 for x in al) / (n - 1) / n) ** .5
        print(f"{a} ÷ {b}: {math.exp(m):.4f} [{math.exp(m - e):.3f}, {math.exp(m + e):.3f}] {n} 組", {k: round(math.exp(sum(v) / len(v)), 3) for k, v in L.items()})
