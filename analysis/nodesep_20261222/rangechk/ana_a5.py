"""nodesep 5.21: P58 61 問 × =1 (a5p_r1)・=5 (a5p_r5)・=5 + A' (a5p_r5n) × 種 1 (60 秒、fba57dfc5) の比べ。
各腕を =1 と比べ、道筋の一致 (状態・ノード・目的値) の数、動いた問題、(秒 + 10) の相乗平均の比 (61 問、時間切れは 60 秒)、
=1 での反転 (ノード LP 以外も含む) の数、HANDOFF の行を出す。python3 ana_a5.py"""
import gzip, json, math, re
R = {}
for l in open("res_a5_FMjE.jsonl"):
    r = json.loads(l)
    R[(r["tag"], r["problem"])] = r["result"]
pf = re.compile(r"polish calls with flips (\d+)")
ph = re.compile(r"MIP: HANDOFF: (.*)")
def log(t, p):
    fl = ho = None
    try:
        for l in gzip.open(f"logs/{t}_{p}_s1_ours.log.gz", "rt", errors="replace"):
            m = pf.search(l)
            if m: fl = int(m.group(1))
            m = ph.search(l)
            if m: ho = m.group(1)[:160]
    except FileNotFoundError:
        pass
    return fl, ho
P = sorted({p for _, p in R})
sec = lambda x: x["time"] if x["status"] == "optimal" else 60.0
key = lambda x: (x["status"], x.get("nodes"), x.get("objective"))
print(f"=1 で反転の起きた問題: {[p for p in P if (log('a5p_r1', p)[0] or 0) > 0]}")
print(f"=1 で解けた数 {sum(1 for p in P if R.get(('a5p_r1', p), {}).get('status') == 'optimal')}")
for t in ("a5p_r5", "a5p_r5n"):
    lr, moved = [], []
    for p in P:
        a, b = R.get(("a5p_r1", p)), R.get((t, p))
        if not a or not b: continue
        lr.append(math.log((sec(b) + 10) / (sec(a) + 10)))
        if key(a) != key(b): moved.append((p, a["status"][:3], b["status"][:3], a.get("nodes"), b.get("nodes"), round(sec(a), 1), round(sec(b), 1)))
    solved = sum(1 for p in P if R.get((t, p), {}).get("status") == "optimal")
    print(f"\n== {t} / =1: {len(lr)} 問、比 {math.exp(sum(lr) / len(lr)):.4f}、解けた {solved}、動いた {len(moved)} 問")
    for m in moved:
        if m[1] == "opt" or m[2] == "opt": print("  ", m)
for p in P:
    h = log("a5p_r5n", p)[1]
    if h and "handoffs 0" not in h: print("HANDOFF", p, h)
