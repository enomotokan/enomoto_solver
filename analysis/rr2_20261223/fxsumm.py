"""RR2FIX の確かめの集計: python3 fxsumm.py res_fx_*.jsonl
問題ごと・腕ごとに、秒 (時間切れは上限)・最初の根の ROOTRESTART2 の判定 (再スタートしたか)・再スタートの回数。
判定が既定と変わった問題と、変わらない問題 (時間差は揺れ) を分けて、腕ごとの (秒+10) の幾何平均の比を出す"""
import gzip, json, math, re, sys, collections
from pathlib import Path
D = Path(__file__).resolve().parent
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); res = r["result"]; arm = r["tag"].split("_")[1]
        t = res["time"] if res.get("status") in ("optimal", "infeasible") else r["tl"]
        lg = D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz"
        dec = None; nrs = 0
        try:
            for x in gzip.open(lg, "rt", errors="replace"):
                m = re.match(r"^MIP: ROOTRESTART2 end: .* -> restart (true|false)", x)
                if m and dec is None: dec = m[1] == "true"
                if re.match(r"^MIP: restart \d+ \(", x): nrs += 1
        except OSError: pass
        R[(r["problem"], r["seed"], r.get("threads", 1))][arm] = (t, res.get("status"), dec, nrs)
arms = ["def", "w", "s", "ws"]
for k, v in sorted(R.items()):
    print(f"{k[0]:20s} s{k[1]} t{k[2]} " + " | ".join(f"{a}: {v[a][0]:6.1f} {'R' if v[a][2] else ('-' if v[a][2] is False else '?')} {v[a][3]}" for a in arms if a in v))
for a in arms[1:]:
    ch = []; same = []
    for k, v in R.items():
        if a not in v or "def" not in v: continue
        lr = math.log((v[a][0] + 10) / (v["def"][0] + 10))
        (ch if v[a][2] != v["def"][2] else same).append((k[0], lr))
    g = lambda L: math.exp(sum(x for _, x in L) / len(L)) if L else float("nan")
    print(f"{a}: 全 {len(ch)+len(same)} 組 {g(ch+same):.3f} | 判定が変わった {len(ch)} 組 {g(ch):.3f} ({', '.join(p for p, _ in ch)}) | 変わらない {len(same)} 組 {g(same):.3f}")
