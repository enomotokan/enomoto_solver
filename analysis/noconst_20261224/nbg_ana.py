"""行・列の多い問題の 4T 120 秒 (res_nbg_t4.jsonl) の表: python3 nbg_ana.py res_nbg_t4.jsonl [res_nbg_t4_s23.jsonl ...]。根の終わり = 最後の ROOTRESTART2 end / 根の強分枝の行の時刻、カットのループの秒、最大 RSS。"""
import gzip, json, re, sys
from pathlib import Path
L = str(Path(__file__).resolve().parent / "logs") + "/"
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)): R.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r
ts = re.compile(r"\((\d+\.\d+)s\)")
def info(r):
    f = L + f"{r['tag']}_{r['problem']}_s{r['seed']}_t4_ours.log.gz"
    root = cut = heur = None; last = None
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            m = ts.search(l)
            if "ROOTRESTART2 end" in l or "root node strong branching" in l:
                root = last
                c = re.search(r"cut loop (\d+\.\d+)s", l)
                if c: cut = float(c.group(1))
            if l.startswith("MIP: root heuristic ") and m: heur = (heur or 0) + 0  # 時刻だけで秒の内訳はない
            if m: last = max(last or 0, float(m.group(1)))
    except OSError: pass
    x = r["result"]
    return dict(st=x["status"][:4], t=round(x.get("time", 0), 1), nodes=x.get("nodes"), rb=x.get("root_bound"), bd=x.get("bound"), ob=x.get("objective"), root=root, cut=cut, rss=r.get("max_rss_mb"))
print("問題 | 種 | 腕 | 状態 | 秒 | 節点 | 根の下界 | 下界 | 目的値 | 根の終わり (秒) | カットのループ (秒) | 最大 RSS MB")
for (p, sd), d in sorted(R.items()):
    for t in ("nbg_def", "nbg_all"):
        if t in d:
            i = info(d[t]); print(p, sd, t[4:], *i.values(), sep=" | ")
