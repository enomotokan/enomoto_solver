"""CUTNOCAP の確かめの集計: python3 ncsumm.py res_nc*.jsonl
問題ごと・腕ごとに、秒 (時間切れは上限)・状態・最初の根のカットの後の界 (最初の CUTSTOP の obj1)・ラウンド数・止まった理由・木に入った時刻・ノード数。
最後に腕ごとの (秒+10) の幾何平均の比 (既定に対して)"""
import gzip, json, math, re, sys, collections
from pathlib import Path
D = Path(__file__).resolve().parent
R = collections.defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); arm = r["tag"].replace("nc_", "")
        lg = D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz"
        cs = None; tree = None
        try:
            for x in gzip.open(lg, "rt", errors="replace"):
                if x.startswith("CUTSTOP") and cs is None: cs = json.loads(x.split(" ", 1)[1])
                m = re.match(r"^TRSTAT: tree start outer ([0-9.]+)", x)
                if m and tree is None: tree = float(m[1])
        except OSError: pass
        res = r["result"]; st = res.get("status")
        t = res["time"] if st in ("optimal", "infeasible") else r["tl"]
        R[(r["problem"], r["seed"])][arm] = dict(t=t, st=st, rb=cs and cs["obj1"], rd=cs and cs["rounds"], why=cs and cs["reason"], tree=tree, nodes=res.get("nodes"), bd=res.get("bound"))
arms = sorted({a for v in R.values() for a in v}, key=lambda a: (a != "def", a))
for (p, s), v in R.items():
    print(f"{p} s{s}")
    for a in arms:
        if a in v:
            x = v[a]
            print(f"   {a:4s} {x['t']:7.1f}s {x['st']:10s} 根 {x['rb'] if x['rb'] is None else format(x['rb'], '.6g'):>12} {x['rd']:>4} 巡 {x['why']:14s} 木 {x['tree']}s ノード {x['nodes']} 界 {x['bd']}")
for a in arms:
    if a == "def": continue
    lr = [math.log((v[a]["t"] + 10) / (v["def"]["t"] + 10)) for v in R.values() if a in v and "def" in v]
    if lr: print(f"{a}: {len(lr)} 組、(秒+10) 幾何平均の比 {math.exp(sum(lr)/len(lr)):.3f}")
